# informes/application/barrer_encargos_use_case/i_barrer_encargos_use_case.py (módulo 122)
from abc import ABC, abstractmethod

from informes.application.barrer_encargos_use_case.dtos.barrer_encargos_input_dto import BarrerEncargosInputDTO
from informes.application.barrer_encargos_use_case.dtos.barrido_output_dto import BarridoOutputDTO


class IBarrerEncargosUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: BarrerEncargosInputDTO) -> BarridoOutputDTO: ...
