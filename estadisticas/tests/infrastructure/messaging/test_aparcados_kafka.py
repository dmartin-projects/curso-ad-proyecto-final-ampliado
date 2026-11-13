"""AparcadosKafka.confirmar() sin Kafka (módulo 89): una entrega fallida no cuenta como "a salvo"."""

from datetime import UTC, datetime

import pytest
from confluent_kafka import KafkaError

from estadisticas.application.shared.dtos.mensaje_input_dto import MensajeInputDTO
from estadisticas.infrastructure.messaging.aparcados_kafka import AparcadosKafka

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
    aparcados = AparcadosKafka("kafka:9092", "aparcados")
    aparcados._productor = ProductorQueFalla(KafkaError(KafkaError.MSG_SIZE_TOO_LARGE))
    aparcados.aparcar(MENSAJE, ValueError("JSON roto"))
    with pytest.raises(RuntimeError):  # el use case deshace el lote y lo repite: mejor eso que perderlo
        aparcados.confirmar()


def test_si_se_entrega_confirmar_no_lanza():
    aparcados = AparcadosKafka("kafka:9092", "aparcados")
    aparcados._productor = ProductorQueFalla()
    aparcados.aparcar(MENSAJE, ValueError("JSON roto"))
    aparcados.confirmar()
