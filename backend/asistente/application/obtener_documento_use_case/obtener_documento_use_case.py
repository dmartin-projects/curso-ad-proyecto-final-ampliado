# asistente/application/obtener_documento_use_case/obtener_documento_use_case.py (módulo 100b)
from asistente.application.obtener_documento_use_case.dtos.obtener_documento_input_dto import ObtenerDocumentoInputDTO
from asistente.application.obtener_documento_use_case.dtos.obtener_documento_output_dto import (
    ObtenerDocumentoOutputDTO,
)
from asistente.application.obtener_documento_use_case.i_obtener_documento_use_case import IObtenerDocumentoUseCase
from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos
from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from core.domain.enums.rol import Rol


class ObtenerDocumentoUseCase(IObtenerDocumentoUseCase):
    rol_minimo = Rol.LECTOR

    def __init__(self, *, documentos: IDocumentoCommandRepository, almacen: IAlmacenDeArchivos):
        self.documentos, self.almacen = documentos, almacen

    def ejecutar(self, entrada: ObtenerDocumentoInputDTO) -> ObtenerDocumentoOutputDTO:
        entrada.actor.exigir(self.rol_minimo)
        documento = self.documentos.obtener(entrada.hogar_id, entrada.documento_id)
        if not documento.puede_verlo(entrada.actor.usuario_id):
            raise DocumentoNoEncontradoException()
        return ObtenerDocumentoOutputDTO(DocumentoOutputDTO.desde_bo(documento), self.almacen.url(documento.ruta))
