"""El relay (módulo 85): publica en orden, marca solo lo confirmado y reintenta lo que falla."""

import json
import uuid
from datetime import date
from decimal import Decimal

import pytest
from confluent_kafka import KafkaError

from conftest import CuentaFactory
from core.domain.vo.actor import Actor
from eventos.domain.exceptions.publicacion_no_confirmada_exception import PublicacionNoConfirmadaException
from eventos.domain.services.mensajes import MOVIMIENTOS
from eventos.infrastructure.relay import publicar_lote as relay
from eventos.models import EventoPendiente
from finanzas.application.eliminar_movimiento_use_case.dtos.eliminar_movimiento_input_dto import (
    EliminarMovimientoInputDTO,
)
from finanzas.application.modificar_movimiento_use_case.dtos.modificar_movimiento_input_dto import (
    ModificarMovimientoInputDTO,
)
from finanzas.application.registrar_movimiento_use_case.dtos.registrar_movimiento_input_dto import (
    RegistrarMovimientoInputDTO,
)
from finanzas.infrastructure import container as finanzas

pytestmark = pytest.mark.django_db


class MensajeEnviado:
    """Lo que confluent_kafka pasa a on_delivery: el topic y la latencia (del produce a la confirmación)."""

    def __init__(self, topic):
        self._topic = topic

    def topic(self):
        return self._topic

    def latency(self):
        return 0.004


class ProductorFalso:
    """Lo mínimo de confluent_kafka.Producer: guarda los mensajes y confirma (o no) al hacer flush()."""

    def __init__(self, falla=False):
        self.mensajes, self.falla, self._pendientes = [], falla, []

    def produce(self, topic, key, value, headers, on_delivery):
        self.mensajes.append({"topic": topic, "key": key, "value": value, "headers": dict(headers)})
        self._pendientes.append((on_delivery, MensajeEnviado(topic)))

    def poll(self, timeout):
        return 0

    def flush(self, timeout=None):
        for avisar, mensaje in self._pendientes:
            avisar(KafkaError(KafkaError._TRANSPORT) if self.falla else None, mensaje)
        self._pendientes = []
        return 0


@pytest.fixture
def tres_eventos(db):
    cuenta = CuentaFactory()
    hogar_id, sistema = cuenta.hogar_id, Actor.sistema()
    EventoPendiente.objects.all().delete()
    m = finanzas.registrar_movimiento().ejecutar(
        RegistrarMovimientoInputDTO(hogar_id, sistema, cuenta.pk, date(2026, 10, 1), Decimal("-10"), "Pan")
    )
    finanzas.modificar_movimiento().ejecutar(
        ModificarMovimientoInputDTO(hogar_id, sistema, m.id, {"importe": Decimal("-1")})
    )
    finanzas.eliminar_movimiento().ejecutar(EliminarMovimientoInputDTO(hogar_id, sistema, m.id))
    return list(EventoPendiente.objects.order_by("id"))


def test_publica_en_orden_con_cabeceras_y_marca(tres_eventos):
    kafka = ProductorFalso()
    assert relay.publicar_lote(kafka) == 3
    claves = {m["key"] for m in kafka.mensajes}
    assert len(claves) == 1  # misma clave: Kafka los pondrá en la misma partición, en este orden
    assert [m["headers"]["tipo"] for m in kafka.mensajes] == [
        "movimiento.creado",
        "movimiento.actualizado",
        "movimiento.eliminado",
    ]
    assert [int(m["headers"]["version"]) for m in kafka.mensajes] == [e.pk for e in tres_eventos]
    assert kafka.mensajes[0]["headers"]["esquema"] == "1"
    assert json.loads(kafka.mensajes[1]["value"])["importe"] == "-1.00"
    assert kafka.mensajes[2]["value"] is None  # tombstone
    assert not EventoPendiente.objects.filter(publicado__isnull=True).exists()
    assert relay.publicar_lote(kafka) == 0  # ya no queda nada


def test_si_kafka_no_confirma_no_se_marca_nada(tres_eventos):
    with pytest.raises(PublicacionNoConfirmadaException):
        relay.publicar_lote(ProductorFalso(falla=True))
    assert EventoPendiente.objects.filter(publicado__isnull=True).count() == 3  # se reintentará entero
    kafka = ProductorFalso()
    assert relay.publicar_lote(kafka) == 3  # Kafka vuelve: sale todo, en el mismo orden


def test_lotes(tres_eventos):
    kafka = ProductorFalso()
    assert relay.publicar_lote(kafka, tamano=2) == 2
    assert relay.publicar_lote(kafka, tamano=2) == 1
    assert [int(m["headers"]["version"]) for m in kafka.mensajes] == [e.pk for e in tres_eventos]


def test_la_traza_viaja_en_la_cabecera(tres_eventos, telemetria):
    from opentelemetry import trace

    cuenta = CuentaFactory()
    entrada = RegistrarMovimientoInputDTO(
        cuenta.hogar_id, Actor.sistema(), cuenta.pk, date(2026, 10, 1), Decimal("-3"), "Pan"
    )
    with trace.get_tracer("test").start_as_current_span("POST /movimientos/") as peticion:
        m = finanzas.registrar_movimiento().ejecutar(entrada)  # el outbox guarda la traza de quien hace el cambio
    ev = EventoPendiente.objects.get(clave=str(m.id), tipo="movimiento.creado")
    assert f"{peticion.get_span_context().trace_id:032x}" in ev.traceparent

    kafka = ProductorFalso()
    relay.publicar_lote(kafka)
    [publicar] = [
        s
        for s in telemetria.spans(f"publish {MOVIMIENTOS}")
        if s.attributes["messaging.kafka.message.key"] == str(m.id)
    ]
    assert publicar.context.trace_id == peticion.get_span_context().trace_id  # misma traza que la petición
    cabecera = next(x["headers"]["traceparent"] for x in kafka.mensajes if x["key"] == str(m.id).encode())
    assert f"{publicar.context.span_id:016x}" in cabecera  # el consumidor colgará del span de publicación


def test_el_sondeo_no_deja_trazas(telemetria):
    """El relay pregunta cada 0,5 s: sin suppress_instrumentation(), 172.800 trazas "SELECT" al día en Tempo."""
    EventoPendiente.objects.all().delete()
    antes = {id(s) for s in telemetria.spans()}
    for _ in range(3):
        assert relay.publicar_lote(ProductorFalso()) == 0
    nuevos = [s for s in telemetria.spans() if id(s) not in antes]
    assert [
        (s.name, s.attributes.get("db.statement", s.attributes.get("db.query.text", ""))[:60]) for s in nuevos
    ] == []


# ── Contra un Kafka de verdad, con SASL_SSL y ACLs (compose.eventos.yaml; fixtures en ../conftest.py) ──
def test_contra_kafka_de_verdad(tres_eventos, nombres, usuario_kafka, kafka, settings):
    """El productor del relay (productor(), con su configuración de verdad) y un usuario con los permisos del relay."""
    import time

    from confluent_kafka import Consumer

    from eventos.infrastructure.messaging.kafka import productor

    relay_ = usuario_kafka("relay")
    settings.KAFKA_USUARIO, settings.KAFKA_CONTRASENA = relay_["sasl.username"], relay_["sasl.password"]
    EventoPendiente.objects.update(topic=nombres.movimientos)
    assert relay.publicar_lote(productor()) == 3

    # Lo comprueba el admin: el relay no puede leer (test_seguridad_kafka.py)
    consumidor = Consumer({**kafka["base"], "group.id": f"test-{uuid.uuid4()}", "auto.offset.reset": "earliest",
                           "enable.auto.commit": False})  # fmt: skip
    consumidor.subscribe([nombres.movimientos])
    leidos, limite = [], time.monotonic() + 30
    while len(leidos) < 3 and time.monotonic() < limite:
        msg = consumidor.poll(1)
        if msg is not None and not msg.error():
            leidos.append(msg)
    consumidor.close()

    assert [dict(m.headers())["tipo"] for m in leidos] == [
        b"movimiento.creado",
        b"movimiento.actualizado",
        b"movimiento.eliminado",
    ]
    assert len({m.partition() for m in leidos}) == 1  # misma clave → las tres en la MISMA partición
    assert leidos[0].offset() < leidos[1].offset() < leidos[2].offset()  # y en orden
    assert leidos[2].value() is None  # el tombstone llega como valor nulo


def test_modulo_124_el_red_del_camino_de_kafka(tres_eventos, telemetria):
    """Una medida por mensaje, con la latencia que da librdkafka (del produce a la confirmación) y el topic."""

    def de_kafka():
        return {
            k: v[0]
            for k, v in telemetria.metrica("gastos.camino.cliente.duracion").items()
            if ("gastos.camino", "kafka") in k
        }

    antes = de_kafka()
    with pytest.raises(PublicacionNoConfirmadaException):
        relay.publicar_lote(ProductorFalso(falla=True))
    relay.publicar_lote(ProductorFalso())
    nuevas = {k: n - antes.get(k, 0) for k, n in de_kafka().items() if n != antes.get(k, 0)}
    base = (("gastos.camino", "kafka"), ("gastos.destino", MOVIMIENTOS), ("gastos.operacion", "publish"))
    assert nuevas == {(*base, ("resultado", "ok")): 3, (("error.type", "_TRANSPORT"), *base, ("resultado", "error")): 3}
