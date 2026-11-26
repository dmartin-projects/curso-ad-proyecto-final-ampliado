"""El topic de aparcados sin Kafka (módulo 89): una entrega fallida no cuenta como "a salvo", y el consumidor no
arranca si el topic no existe."""

import threading
from datetime import UTC, datetime

import pytest
from confluent_kafka import KafkaError
from confluent_kafka.admin import ClusterMetadata, TopicMetadata

from estadisticas.application.shared.dtos.mensaje_input_dto import MensajeInputDTO
from estadisticas.infrastructure.consumer import consumidor_kafka
from estadisticas.infrastructure.messaging.aparcados_kafka import AparcadosKafka, comprobar_topic

MENSAJE = MensajeInputDTO(
    topic="t", particion=0, offset=7, clave="1", valor=b"{", marca=datetime(2026, 10, 15, tzinfo=UTC),
    cabeceras={"version": "1"},
)  # fmt: skip


class ProductorQueFalla:
    """Como el de confluent_kafka: flush() devuelve cuántos quedan EN COLA, y una entrega que falla sale de la cola
    (0 pendientes): solo lo cuenta su on_delivery."""

    def __init__(self, error=None):
        self.error, self.entregas = error, []

    def produce(self, topic, key, value, headers, on_delivery):
        self.entregas.append(on_delivery)

    def flush(self, timeout):
        for avisar in self.entregas:
            avisar(self.error, None)
        self.entregas = []
        return 0


def test_una_entrega_fallida_hace_que_confirmar_lance():
    aparcados = AparcadosKafka({"bootstrap.servers": "kafka:9092"}, "aparcados")
    aparcados._productor = ProductorQueFalla(KafkaError(KafkaError.MSG_SIZE_TOO_LARGE))
    aparcados.aparcar(MENSAJE, ValueError("JSON roto"))
    with pytest.raises(RuntimeError):  # el use case deshace el lote y lo repite: mejor eso que perderlo
        aparcados.confirmar()


def test_si_se_entrega_confirmar_no_lanza():
    aparcados = AparcadosKafka({"bootstrap.servers": "kafka:9092"}, "aparcados")
    aparcados._productor = ProductorQueFalla()
    aparcados.aparcar(MENSAJE, ValueError("JSON roto"))
    aparcados.confirmar()


# ── El topic lo crea `manage.py crear_topics`; el consumidor solo comprueba que existe ──
class ConsumidorFake:
    """Lo que el consumidor usa al arrancar: list_topics() (los metadatos, como el broker) y subscribe()."""

    def __init__(self, existentes):
        self.existentes, self.suscrito = existentes, None

    def list_topics(self, topic, timeout):
        meta, cluster = TopicMetadata(), ClusterMetadata()
        meta.topic = topic
        if topic not in self.existentes:  # lo que responde el broker si no existe (y no los crea solo)
            meta.error = KafkaError(KafkaError.UNKNOWN_TOPIC_OR_PART)
        cluster.topics = {topic: meta}
        return cluster

    def subscribe(self, topics):
        self.suscrito = topics


def test_comprobar_topic_pasa_si_existe_y_lanza_si_no():
    comprobar_topic(ConsumidorFake({"estadisticas.aparcados"}), "estadisticas.aparcados")
    with pytest.raises(RuntimeError, match="crear_topics"):
        comprobar_topic(ConsumidorFake(set()), "estadisticas.aparcados")


def test_sin_el_topic_de_aparcados_el_consumidor_no_arranca():
    """Ni crea el topic ni empieza a leer: un mensaje venenoso no tendría dónde ir."""
    consumidor = ConsumidorFake({"gastos.movimientos", "gastos.membresias"})  # todos menos el de aparcados
    with pytest.raises(RuntimeError, match="estadisticas.aparcados"):
        consumidor_kafka.ejecutar(threading.Event(), consumidor)
    assert consumidor.suscrito is None
