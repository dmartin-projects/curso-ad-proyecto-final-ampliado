# asistente/application/revisar_valoracion_use_case/i_revisar_valoracion_use_case.py (módulo 103)
from abc import ABC, abstractmethod

from asistente.application.revisar_valoracion_use_case.dtos.revisar_valoracion_input_dto import (
    RevisarValoracionInputDTO,
)


class IRevisarValoracionUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: RevisarValoracionInputDTO) -> None:
        """Para el personal: un 👎 revisado sale de la cola (convertido en caso del golden set, o descartado)."""
