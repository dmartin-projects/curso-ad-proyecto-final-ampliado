# asistente/application/borrar_documento_use_case/borrar_documento_use_case.py (módulo 100b)
from asistente.application.borrar_documento_use_case.dtos.borrar_documento_input_dto import BorrarDocumentoInputDTO
from asistente.application.borrar_documento_use_case.i_borrar_documento_use_case import IBorrarDocumentoUseCase
from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.rol import Rol
from core.domain.exceptions.sin_permiso_exception import SinPermisoException


class BorrarDocumentoUseCase(IBorrarDocumentoUseCase):
    rol_minimo = Rol.MIEMBRO

    def __init__(
        self,
        *,
        documentos: IDocumentoCommandRepository,
        indice: IIndiceDeDocumentos,
        almacen: IAlmacenDeArchivos,
        uow: IUnidadDeTrabajo,
    ):
        self.documentos, self.indice, self.almacen, self.uow = documentos, indice, almacen, uow

    def ejecutar(self, entrada: BorrarDocumentoInputDTO) -> None:
        entrada.actor.exigir(self.rol_minimo)
        with self.uow:
            documento = self.documentos.obtener(entrada.hogar_id, entrada.documento_id, bloquear=True)
            if not documento.puede_verlo(entrada.actor.usuario_id):
                raise DocumentoNoEncontradoException()
            if not documento.puede_cambiarlo(entrada.actor.usuario_id, entrada.actor.rol == Rol.ADMIN):
                raise SinPermisoException("Lo borra quien lo subió o un administrador del hogar.")
            self.indice.borrar_documento(documento.id)
            self.documentos.eliminar(documento)
            ruta = documento.ruta
        self.almacen.borrar(ruta)  # después: si la transacción no se confirma, el archivo sigue (y su fila también)
