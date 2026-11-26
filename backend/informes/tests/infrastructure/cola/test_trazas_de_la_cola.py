"""La traza de las respuestas del maquetador (módulo 124), contra RabbitMQ de verdad y con OpenTelemetry en memoria: la
respuesta trae el traceparent de la publicación del maquetador y Django la procesa como su hija, con el trabajo_id en
los logs. La ida (el encargo por el outbox y el relay), en eventos/tests/infrastructure/rabbitmq/."""

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from opentelemetry import trace

from conftest import HogarFactory
from core.infrastructure.logging.request_id import RequestIdFilter
from eventos.tests.infrastructure.rabbitmq.broker import conectar
from informes.infrastructure.cola import mensajes
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual
from informes.infrastructure.storage.entregas_en_el_almacen import ruta_de_entrega
from informes.tests.infrastructure.cola.test_cola_rabbitmq import OCT, escuchar
from informes.tests.infrastructure.test_trazas_entre_servicios import de_la_traza

TRAZA_DEL_MAQUETADOR = "4bf92f3577b34da6a3ce929d0e0e4736"  # la de un encargo, puesta a mano como la pondría él
PUBLICACION_DEL_MAQUETADOR = "00f067aa0ba902b7"


class Registros(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.vistos: list[logging.LogRecord] = []

    def emit(self, record):
        self.vistos.append(record)


def contestar_con_traza(vhost, tipo, cuerpo, trabajo):
    """Una respuesta como la publica el maquetador: con su traceparent en las cabeceras."""
    import amqp

    c = conectar("maquetador", vhost)
    try:
        canal = c.channel()
        canal.confirm_select()
        m = amqp.Message(
            cuerpo, content_type="application/json", correlation_id=trabajo, type=tipo, user_id="maquetador",
            message_id=str(uuid.uuid4()), delivery_mode=2,
            application_headers={"traceparent": f"00-{TRAZA_DEL_MAQUETADOR}-{PUBLICACION_DEL_MAQUETADOR}-01"},
        )  # fmt: skip
        canal.basic_publish_confirm(m, exchange="gastos.informes.respuestas", routing_key="gastos.informes.respuestas")
    finally:
        c.release()


@pytest.mark.django_db(transaction=True)
def test_la_respuesta_se_procesa_en_la_traza_del_maquetador_con_el_trabajo_en_los_logs(vhost, telemetria):
    hogar = HogarFactory()
    trabajo = str(uuid.uuid4())
    InformeMensual.objects.create(
        hogar=hogar, mes=OCT.inicio, estado="encargado", trabajo_id=trabajo, intentos=1, encargado_en=datetime.now(UTC)
    )
    pdf = b"%PDF-1.7 informe"
    clave = default_storage.save(ruta_de_entrega(hogar.pk, OCT, trabajo), ContentFile(pdf))
    bueno = json.dumps(
        {"trabajoId": trabajo, "clave": clave, "tamano": str(len(pdf)), "sha256": hashlib.sha256(pdf).hexdigest()}
    ).encode()
    contestar_con_traza(vhost, mensajes.MAQUETADO, bueno, trabajo)
    contestar_con_traza(vhost, mensajes.MAQUETADO, b"{roto", trabajo)  # a la DLQ: con su log de error

    registros = Registros()
    registros.addFilter(RequestIdFilter())  # el filtro del handler de consola de LOGGING: traza, span, trabajo_id
    consumidor = logging.getLogger("informes.infrastructure.consumidores.respuestas_del_maquetador")
    consumidor.addHandler(registros)
    try:
        resultados, _ = escuchar(vhost, 3)
    finally:
        consumidor.removeHandler(registros)

    assert resultados == ["aceptada", "dlq"]
    procesados = [s for s in de_la_traza(telemetria, TRAZA_DEL_MAQUETADOR) if s.name.startswith("process ")]
    assert [s.attributes["gastos.resultado"] for s in procesados] == ["aceptada", "dlq"]
    assert all(f"{s.parent.span_id:016x}" == PUBLICACION_DEL_MAQUETADOR for s in procesados)
    assert all(s.kind is trace.SpanKind.CONSUMER for s in procesados)
    [error] = [r for r in registros.vistos if "a la DLQ" in r.getMessage()]
    assert error.trabajo_id == trabajo and error.traza == TRAZA_DEL_MAQUETADOR  # en el JSON: trabajo_id y trace_id
    servidor = telemetria.metrica("gastos.camino.servidor.duracion")
    assert any(("error.type", "dlq") in k and ("gastos.camino", "amqp") in k for k in servidor)
