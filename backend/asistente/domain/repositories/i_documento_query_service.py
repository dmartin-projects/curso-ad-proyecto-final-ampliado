# asistente/domain/repositories/i_documento_query_service.py — la lista de documentos del hogar (módulo 100b)
from abc import ABC, abstractmethod

from asistente.domain.read_models.documento_listado import DocumentoListado
from asistente.domain.vo.lector import Lector


class IDocumentoQueryService(ABC):
    @abstractmethod
    def listar(self, lector: Lector) -> list[DocumentoListado]:
        """Los del hogar que esa persona puede ver (los de todos y los suyos privados), los más recientes primero."""
