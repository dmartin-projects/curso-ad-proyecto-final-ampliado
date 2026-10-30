# asistente/application/indexar_documento_use_case/i_indexar_documento_use_case.py (módulo 100b)
from abc import ABC, abstractmethod

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import IndexarDocumentoInputDTO
from asistente.application.indexar_documento_use_case.dtos.indexar_documento_output_dto import (
    IndexarDocumentoOutputDTO,
)


class IIndexarDocumentoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: IndexarDocumentoInputDTO) -> IndexarDocumentoOutputDTO:
        """Lo lee, lo trocea y deja su índice al día (incremental). Si no se puede leer, queda ILEGIBLE."""
