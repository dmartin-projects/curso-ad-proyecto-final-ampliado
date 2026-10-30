# asistente/application/obtener_documento_use_case/i_obtener_documento_use_case.py (módulo 100b)
from abc import ABC, abstractmethod

from asistente.application.obtener_documento_use_case.dtos.obtener_documento_input_dto import ObtenerDocumentoInputDTO
from asistente.application.obtener_documento_use_case.dtos.obtener_documento_output_dto import (
    ObtenerDocumentoOutputDTO,
)


class IObtenerDocumentoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: ObtenerDocumentoInputDTO) -> ObtenerDocumentoOutputDTO:
        """DocumentoNoEncontradoException también si es privado de otra persona."""
