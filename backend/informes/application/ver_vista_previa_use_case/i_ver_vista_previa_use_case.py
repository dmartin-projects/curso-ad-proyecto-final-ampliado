# informes/application/ver_vista_previa_use_case/i_ver_vista_previa_use_case.py (módulo 118)
from abc import ABC, abstractmethod

from informes.application.ver_vista_previa_use_case.dtos.ver_vista_previa_input_dto import VerVistaPreviaInputDTO


class IVerVistaPreviaUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: VerVistaPreviaInputDTO) -> bytes: ...
