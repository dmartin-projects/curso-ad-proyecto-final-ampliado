# informes/application/confirmar_encargos_use_case/i_confirmar_encargos_use_case.py (módulo 122)
from abc import ABC, abstractmethod

from informes.application.confirmar_encargos_use_case.dtos.confirmar_encargos_input_dto import (
    ConfirmarEncargosInputDTO,
)


class IConfirmarEncargosUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: ConfirmarEncargosInputDTO) -> int: ...
