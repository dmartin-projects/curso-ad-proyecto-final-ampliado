# eventos/application/ports/i_broker.py — a dónde publica el relay: Kafka o RabbitMQ (módulos 85, 88 y 122)
from abc import ABC, abstractmethod

from eventos.domain.bo.evento_pendiente import EventoPendiente


class IBroker(ABC):
    @abstractmethod
    def publicar(self, lote: list[EventoPendiente]) -> None:
        """Envía el lote en orden y espera la confirmación de TODO: si falta alguna, PublicacionNoConfirmadaException.
        Un adapter por broker (BrokerKafka, BrokerRabbitMQ): el use case no sabe a cuál habla."""
