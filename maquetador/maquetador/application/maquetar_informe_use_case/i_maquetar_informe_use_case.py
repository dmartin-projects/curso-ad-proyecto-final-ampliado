# maquetador/application/maquetar_informe_use_case/i_maquetar_informe_use_case.py (módulo 118)
from abc import ABC, abstractmethod

from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO
from maquetador.application.maquetar_informe_use_case.dtos.pdf_output_dto import PdfOutputDTO


class IMaquetarInformeUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: MaquetarInformeInputDTO) -> PdfOutputDTO: ...
