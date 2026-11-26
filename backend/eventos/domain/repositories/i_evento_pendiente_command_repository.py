# eventos/domain/repositories/i_evento_pendiente_command_repository.py — el lado de escritura del relay (módulos 85, 88 y 122)
from abc import ABC, abstractmethod
from datetime import datetime

from eventos.domain.bo.evento_pendiente import EventoPendiente
from eventos.domain.enums.destino import Destino


class IEventoPendienteCommandRepository(ABC):
    """La bandeja de salida del relay: lo que falta por publicar y marcarlo como publicado."""

    @abstractmethod
    def pendientes(self, tamano: int, destino: Destino = Destino.KAFKA) -> list[EventoPendiente]:
        """Los más antiguos sin publicar de ese destino, en orden de id y BLOQUEADOS hasta el final de la transacción."""

    @abstractmethod
    def marcar_publicados(self, ids: list[int], cuando: datetime) -> None: ...
