# asistente/application/listar_documentos_use_case/listar_documentos_use_case.py (módulo 100b)
from asistente.application.listar_documentos_use_case.dtos.listar_documentos_input_dto import ListarDocumentosInputDTO
from asistente.application.listar_documentos_use_case.i_listar_documentos_use_case import IListarDocumentosUseCase
from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO
from asistente.domain.repositories.i_documento_query_service import IDocumentoQueryService
from asistente.domain.vo.lector import Lector
from core.domain.enums.rol import Rol


class ListarDocumentosUseCase(IListarDocumentosUseCase):
    rol_minimo = Rol.LECTOR

    def __init__(self, *, consultas: IDocumentoQueryService):
        self.consultas = consultas

    def ejecutar(self, entrada: ListarDocumentosInputDTO) -> list[DocumentoOutputDTO]:
        entrada.actor.exigir(self.rol_minimo)
        lector = Lector(entrada.hogar_id, entrada.actor.usuario_id)
        return [DocumentoOutputDTO.desde_read_model(d) for d in self.consultas.listar(lector)]
