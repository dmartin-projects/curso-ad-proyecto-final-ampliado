# asistente/application/cambiar_documento_use_case/cambiar_documento_use_case.py (módulo 100b)
from asistente.application.cambiar_documento_use_case.dtos.cambiar_documento_input_dto import CambiarDocumentoInputDTO
from asistente.application.cambiar_documento_use_case.i_cambiar_documento_use_case import ICambiarDocumentoUseCase
from asistente.application.ports.i_programador_de_indexado import IProgramadorDeIndexado
from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO
from asistente.domain.bo.documento_del_hogar import DocumentoDelHogar
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.rol import Rol
from core.domain.exceptions.sin_permiso_exception import SinPermisoException


class CambiarDocumentoUseCase(ICambiarDocumentoUseCase):
    rol_minimo = Rol.MIEMBRO

    def __init__(
        self,
        *,
        documentos: IDocumentoCommandRepository,
        indice: IIndiceDeDocumentos,
        programador: IProgramadorDeIndexado,
        uow: IUnidadDeTrabajo,
    ):
        self.documentos, self.indice, self.programador, self.uow = documentos, indice, programador, uow

    def ejecutar(self, entrada: CambiarDocumentoInputDTO) -> DocumentoOutputDTO:
        entrada.actor.exigir(self.rol_minimo)
        with self.uow:
            documento = self.documentos.obtener(entrada.hogar_id, entrada.documento_id, bloquear=True)
            usuario_id, es_admin = entrada.actor.usuario_id, entrada.actor.rol == Rol.ADMIN
            if not documento.puede_verlo(usuario_id):
                raise DocumentoNoEncontradoException()  # lo privado de otro, ni existe
            if not documento.puede_cambiarlo(usuario_id, es_admin):
                raise SinPermisoException("Lo cambia quien lo subió o un administrador del hogar.")
            nombre_antes, visibilidad_antes = documento.nombre, documento.visibilidad
            _aplicar(documento, entrada)
            self.documentos.guardar(documento)
            if documento.visibilidad != visibilidad_antes:
                # Quien lo ve y quien encuentra sus trozos cambian A LA VEZ (misma transacción): no hay un momento en
                # que el documento ya es privado pero sus trozos siguen saliendo en las búsquedas de los demás
                self.indice.cambiar_permisos(documento.id, documento.visibilidad, documento.subido_por_id)
            if documento.nombre != nombre_antes:
                self.programador.programar(documento.hogar_id, documento.id)  # el nombre va en lo que se embebe
        return DocumentoOutputDTO.desde_bo(documento)


def _aplicar(documento: DocumentoDelHogar, entrada: CambiarDocumentoInputDTO) -> None:
    if entrada.nombre is not None:
        documento.nombre = entrada.nombre
        documento.__post_init__()  # las mismas reglas que al subirlo
    if entrada.tipo is not None:
        documento.tipo = entrada.tipo
    if entrada.visibilidad is not None:
        documento.visibilidad = entrada.visibilidad
