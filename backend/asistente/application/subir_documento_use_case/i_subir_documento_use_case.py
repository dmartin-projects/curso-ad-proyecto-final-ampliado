# asistente/application/subir_documento_use_case/i_subir_documento_use_case.py (módulo 100b)
from abc import ABC, abstractmethod

from asistente.application.subir_documento_use_case.dtos.subir_documento_input_dto import SubirDocumentoInputDTO
from asistente.application.subir_documento_use_case.dtos.subir_documento_output_dto import SubirDocumentoOutputDTO


class ISubirDocumentoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: SubirDocumentoInputDTO) -> SubirDocumentoOutputDTO:
        """Lo guarda (PENDIENTE) y programa su lectura e indexado; si ya estaba, devuelve ese."""
