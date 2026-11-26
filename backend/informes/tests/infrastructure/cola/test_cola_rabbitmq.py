"""Las respuestas del maquetador en Django (módulo 122), contra RabbitMQ de verdad: el consumidor (inbox y DLQ) y los
nombres del canal, los de las definiciones. El encargo que sale por el relay, en eventos/tests/infrastructure/rabbitmq/."""

import hashlib
import json
import threading
import time
import uuid
from datetime import UTC, datetime

import amqp
import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from conftest import HogarFactory
from core.domain.vo.mes import Mes
from eventos.tests.infrastructure.rabbitmq.broker import conectar, contar, rmq
from informes.infrastructure import container as informes
from informes.infrastructure.cola import mensajes, nombres
from informes.infrastructure.consumidores.respuestas_del_maquetador import ConsumidorDeRespuestas
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual
from informes.infrastructure.storage.entregas_en_el_almacen import ruta_de_entrega

OCT = Mes(2026, 10)
DEFS = rmq.definiciones.topologia()


def test_los_nombres_de_django_son_los_de_las_definiciones():
    colas = {q["name"] for q in DEFS["queues"]}
    exchanges = {x["name"] for x in DEFS["exchanges"]}
    assert {nombres.COLA_RESPUESTAS, nombres.COLA_RESPUESTAS_DLQ} <= colas
    assert {nombres.EXCHANGE_ENCARGOS, nombres.COLA_RESPUESTAS} <= exchanges  # el reply_to es exchange y cola
    assert all(q["arguments"]["x-queue-type"] == "quorum" and q["durable"] for q in DEFS["queues"])


# ── Las respuestas ──
def contestar(vhost, tipo, cuerpo, correlation_id, *, usuario="maquetador"):
    c = conectar(usuario, vhost)
    try:
        canal = c.channel()
        canal.confirm_select()
        m = amqp.Message(
            cuerpo, content_type="application/json", correlation_id=correlation_id, type=tipo, user_id=usuario,
            message_id=str(uuid.uuid4()), delivery_mode=2,
        )  # fmt: skip
        canal.basic_publish_confirm(m, exchange="gastos.informes.respuestas", routing_key="gastos.informes.respuestas")
    finally:
        c.release()


def escuchar(vhost, segundos):
    c = conectar("gastos-respuestas", vhost)
    resultados = []
    consumidor = ConsumidorDeRespuestas(c, recibir=informes.recibir_maquetacion)
    original = consumidor.procesar
    consumidor.procesar = lambda m: resultados.append(original(m))
    hilo = threading.Thread(target=consumidor.escuchar, daemon=True)
    hilo.start()
    time.sleep(segundos)
    consumidor.detener()
    hilo.join(5)
    canal = c.channel()
    en_dlq = consumidor.medir_dlq(canal)
    c.release()
    return resultados, en_dlq


@pytest.mark.django_db(transaction=True)
def test_el_consumidor_acepta_la_buena_descarta_la_repetida_y_aparca_lo_ilegible(vhost):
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
    contestar(vhost, mensajes.MAQUETADO, bueno, trabajo)
    contestar(vhost, mensajes.MAQUETADO, bueno, trabajo)  # la misma, otra vez (un encargo que se entregó dos veces)
    contestar(vhost, mensajes.MAQUETADO, b"{no es json", trabajo)
    contestar(vhost, "celery.task", bueno, trabajo)
    contestar(vhost, mensajes.MAQUETADO, bueno, "otro-trabajo")

    resultados, en_dlq = escuchar(vhost, 3)

    assert resultados == ["aceptada", "descartada", "dlq", "dlq", "dlq"]
    informe = InformeMensual.objects.get(trabajo_id=trabajo)
    assert informe.estado == "listo" and informe.archivo.name == clave and informe.tamano == len(pdf)
    assert en_dlq == 3  # gastos.informes.respuestas.dlq: lo que no se pudo leer, para mirarlo
    assert contar("gastos.informes.respuestas", vhost, usuario="gastos-respuestas") == 0  # todo con ack o reject
