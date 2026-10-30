# asistente/domain/repositories/i_valoracion_query_service.py (módulo 103)
from abc import ABC, abstractmethod
from datetime import datetime

from asistente.domain.read_models.respuesta_valorable import RespuestaValorable
from asistente.domain.read_models.valoracion_pendiente import ValoracionPendiente
from asistente.domain.read_models.valoraciones_de_version import ValoracionesDeVersion


class IValoracionQueryService(ABC):
    @abstractmethod
    def respuesta(
        self, usuario_id: int, hogar_id: int, conversacion_id: int, mensaje_id: int
    ) -> RespuestaValorable | None:
        """Una respuesta COMPLETA del asistente en una conversación de esa persona en ese hogar; si no, None."""

    @abstractmethod
    def de_la_persona(self, usuario_id: int, hogar_id: int) -> dict[int, tuple[str, str]]:
        """Ejercicio 2 del 107: sus valoraciones en ese hogar, por respuesta: {mensaje_id: (valor, comentario)}."""

    @abstractmethod
    def por_version(self, desde: datetime) -> tuple[ValoracionesDeVersion, ...]:
        """👍 y 👎 desde `desde`, por versión del prompt (la más reciente, primero)."""

    @abstractmethod
    def pendientes(self, limite: int) -> tuple[ValoracionPendiente, ...]:
        """Los 👎 sin revisar, de los más antiguos a los más nuevos."""
