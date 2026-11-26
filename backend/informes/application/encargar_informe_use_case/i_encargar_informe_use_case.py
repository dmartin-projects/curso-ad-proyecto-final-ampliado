# informes/application/encargar_informe_use_case/i_encargar_informe_use_case.py (módulo 122)
from abc import ABC, abstractmethod

from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.application.encargar_informe_use_case.dtos.encargo_output_dto import EncargoOutputDTO


class IEncargarInformeUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: EncargarInformeInputDTO) -> EncargoOutputDTO: ...
