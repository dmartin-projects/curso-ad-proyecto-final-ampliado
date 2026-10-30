# asistente/application/quitar_valoracion_use_case/i_quitar_valoracion_use_case.py (módulo 103)
from abc import ABC, abstractmethod

from asistente.application.quitar_valoracion_use_case.dtos.quitar_valoracion_input_dto import QuitarValoracionInputDTO


class IQuitarValoracionUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: QuitarValoracionInputDTO) -> None:
        """Quita la valoración de quien pide sobre una respuesta suya (si no había, no pasa nada: idempotente)."""
