# asistente/application/borrar_documento_use_case/i_borrar_documento_use_case.py (módulo 100b)
from abc import ABC, abstractmethod

from asistente.application.borrar_documento_use_case.dtos.borrar_documento_input_dto import BorrarDocumentoInputDTO


class IBorrarDocumentoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: BorrarDocumentoInputDTO) -> None:
        """El documento, sus trozos y el archivo."""
