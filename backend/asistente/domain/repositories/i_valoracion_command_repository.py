# asistente/domain/repositories/i_valoracion_command_repository.py (módulo 103)
from abc import ABC, abstractmethod

from asistente.domain.bo.valoracion import Valoracion


class IValoracionCommandRepository(ABC):
    @abstractmethod
    def de_la_respuesta(self, usuario_id: int, mensaje_id: int) -> Valoracion | None:
        """La de esa persona sobre esa respuesta, si la ha valorado."""

    @abstractmethod
    def obtener(self, valoracion_id: int) -> Valoracion:
        """Por su id (la revisión), o ValoracionNoEncontradaException."""

    @abstractmethod
    def guardar(self, valoracion: Valoracion) -> None: ...

    @abstractmethod
    def eliminar(self, valoracion: Valoracion) -> None: ...
