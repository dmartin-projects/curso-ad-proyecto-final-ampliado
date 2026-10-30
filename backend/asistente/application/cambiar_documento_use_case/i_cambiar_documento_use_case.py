# asistente/application/cambiar_documento_use_case/i_cambiar_documento_use_case.py (módulo 100b)
from abc import ABC, abstractmethod

from asistente.application.cambiar_documento_use_case.dtos.cambiar_documento_input_dto import CambiarDocumentoInputDTO
from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO


class ICambiarDocumentoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: CambiarDocumentoInputDTO) -> DocumentoOutputDTO:
        """Nombre, tipo o quién lo ve. Lo cambia quien lo subió (o un administrador, si es de todo el hogar)."""
