# asistente/application/listar_documentos_use_case/i_listar_documentos_use_case.py (módulo 100b)
from abc import ABC, abstractmethod

from asistente.application.listar_documentos_use_case.dtos.listar_documentos_input_dto import ListarDocumentosInputDTO
from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO


class IListarDocumentosUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: ListarDocumentosInputDTO) -> list[DocumentoOutputDTO]: ...
