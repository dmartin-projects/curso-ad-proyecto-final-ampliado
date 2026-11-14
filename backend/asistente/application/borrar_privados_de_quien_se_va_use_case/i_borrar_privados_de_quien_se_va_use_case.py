# asistente/application/borrar_privados_de_quien_se_va_use_case/i_borrar_privados_de_quien_se_va_use_case.py
from abc import ABC, abstractmethod

from asistente.application.borrar_privados_de_quien_se_va_use_case.dtos.borrar_privados_de_quien_se_va_input_dto import (
    BorrarPrivadosDeQuienSeVaInputDTO,
)


class IBorrarPrivadosDeQuienSeVaUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: BorrarPrivadosDeQuienSeVaInputDTO) -> int:
        """Cuántos ha borrado (documento, trozos y archivo)."""
