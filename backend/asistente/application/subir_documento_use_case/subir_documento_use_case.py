# asistente/application/subir_documento_use_case/subir_documento_use_case.py (módulo 100b)
import hashlib

from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos
from asistente.application.ports.i_programador_de_indexado import IProgramadorDeIndexado
from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO
from asistente.application.subir_documento_use_case.dtos.subir_documento_input_dto import SubirDocumentoInputDTO
from asistente.application.subir_documento_use_case.dtos.subir_documento_output_dto import SubirDocumentoOutputDTO
from asistente.application.subir_documento_use_case.i_subir_documento_use_case import ISubirDocumentoUseCase
from asistente.domain.bo.documento_del_hogar import DocumentoDelHogar
from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.rol import Rol
from core.domain.exceptions.validacion_exception import ValidacionException


class SubirDocumentoUseCase(ISubirDocumentoUseCase):
    rol_minimo = Rol.MIEMBRO  # un lector consulta; subir documentos al hogar es aportar datos

    def __init__(
        self,
        *,
        documentos: IDocumentoCommandRepository,
        almacen: IAlmacenDeArchivos,
        programador: IProgramadorDeIndexado,
        reloj: IReloj,
        uow: IUnidadDeTrabajo,
        max_documentos: int = 100,  # ejercicio 2
    ):
        self.documentos, self.almacen, self.programador = documentos, almacen, programador
        self.reloj, self.uow = reloj, uow
        self.max_documentos = max_documentos

    def ejecutar(self, entrada: SubirDocumentoInputDTO) -> SubirDocumentoOutputDTO:
        entrada.actor.exigir(self.rol_minimo)
        formato = FormatoDeDocumento.de_tipo_mime(entrada.tipo_mime)
        if formato is None:
            raise ValidacionException("Se admiten PDF, Word (.docx), HTML y texto.", campo="archivo")
        huella = hashlib.sha256(entrada.contenido).hexdigest()
        with self.uow:
            ya = self.documentos.con_huella(entrada.hogar_id, huella, entrada.actor.usuario_id)
            if ya is not None:  # el mismo archivo dos veces: un documento, no dos (ni dos indexados)
                return SubirDocumentoOutputDTO(DocumentoOutputDTO.desde_bo(ya), repetido=True)
            if self.documentos.contar(entrada.hogar_id) >= self.max_documentos:  # ejercicio 2: después del repetido
                raise ValidacionException(
                    f"El hogar ya tiene {self.max_documentos} documentos: borra alguno que no haga falta.",
                    campo="archivo",
                )
            documento = DocumentoDelHogar(
                hogar_id=entrada.hogar_id,
                subido_por_id=entrada.actor.usuario_id,
                nombre=entrada.nombre,
                tipo=entrada.tipo,
                formato=formato,
                visibilidad=entrada.visibilidad,
                ruta="",
                huella=huella,
                tamano=len(entrada.contenido),
                creado=self.reloj.ahora(),
            )  # valida nombre y tamaño ANTES de guardar el archivo
            documento.ruta = self.almacen.guardar(f"documentos/{entrada.hogar_id}", entrada.contenido)
            self.documentos.guardar(documento)
            self.programador.programar(entrada.hogar_id, documento.id)  # al confirmar: el worker lo lee guardado
        return SubirDocumentoOutputDTO(DocumentoOutputDTO.desde_bo(documento), repetido=False)
