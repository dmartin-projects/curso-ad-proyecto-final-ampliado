# asistente/application/indexar_documento_use_case/indexar_documento_use_case.py (módulo 100b)
"""Incremental, como la ayuda: cada trozo lleva la huella de su texto y el modelo de su vector, y solo se embebe lo que
ha cambiado. Reindexar un documento que no ha cambiado no llama al modelo; renombrarlo (el nombre va en el texto que se
embebe) recalcula sus trozos; cambiar un modelo de embeddings recalcula todos, pero de uno en uno, sin parar el chat.

La lectura (y el OCR, que tarda) y los vectores van FUERA de la transacción: mientras, nada está bloqueado. Lo que se
escribe (los trozos y el estado del documento) va junto: o los dos o ninguno."""

from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import IndexarDocumentoInputDTO
from asistente.application.indexar_documento_use_case.dtos.indexar_documento_output_dto import (
    IndexarDocumentoOutputDTO,
)
from asistente.application.indexar_documento_use_case.i_indexar_documento_use_case import IIndexarDocumentoUseCase
from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos
from asistente.application.ports.i_embeddings import IEmbeddings
from asistente.application.ports.i_extractor_de_texto import IExtractorDeTexto
from asistente.domain.exceptions.documento_ilegible_exception import DocumentoIlegibleException
from asistente.domain.exceptions.embeddings_no_disponibles_exception import EmbeddingsNoDisponiblesException
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from asistente.domain.services.trocear_documento import trocear_documento
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo


class IndexarDocumentoUseCase(IIndexarDocumentoUseCase):
    def __init__(
        self,
        *,
        documentos: IDocumentoCommandRepository,
        almacen: IAlmacenDeArchivos,
        extractor: IExtractorDeTexto,
        indice: IIndiceDeDocumentos,
        embeddings: IEmbeddings | None,
        uow: IUnidadDeTrabajo,
    ):
        self.documentos, self.almacen, self.extractor = documentos, almacen, extractor
        self.indice, self.embeddings, self.uow = indice, embeddings, uow

    def ejecutar(self, entrada: IndexarDocumentoInputDTO) -> IndexarDocumentoOutputDTO:
        documento = self.documentos.obtener(entrada.hogar_id, entrada.documento_id)
        if entrada.renunciar:
            return self._ilegible(entrada, entrada.renunciar)
        try:
            paginas = self.extractor.extraer(self.almacen.leer(documento.ruta), documento.formato)
        except DocumentoIlegibleException as e:
            return self._ilegible(entrada, e.mensaje)
        trozos = trocear_documento(documento.id, documento.nombre, paginas)
        modelo = self._modelo()
        # Los vectores, también FUERA del bloqueo (CPU: segundos con cientos de trozos): mientras, cambiar_documento y
        # borrar_documento no esperan. Con las huellas de ahora; dentro, si han cambiado entre medias, se repite
        antes = {} if entrada.reconstruir else self.indice.huellas(documento.id)
        vectores, modelo = self._vectores([t for t in trozos if antes.get(t.clave) != (t.huella, modelo)], modelo)
        with self.uow:
            # Otra vez, y bloqueado: extraer (con OCR) puede tardar minutos, y en ese rato alguien puede haberlo hecho
            # privado. Los trozos se guardan con el permiso de AHORA, y cambiar_documento espera a que terminemos
            documento = self.documentos.obtener(entrada.hogar_id, entrada.documento_id, bloquear=True)
            if entrada.reconstruir:
                self.indice.borrar_documento(documento.id)
            guardadas = self.indice.huellas(documento.id)
            cambiados = [t for t in trozos if guardadas.get(t.clave) != (t.huella, modelo)]
            if guardadas != antes and not entrada.reconstruir:  # otro indexado ha escrito entre medias: rara vez
                vectores, modelo = self._vectores(cambiados, modelo)
            self.indice.guardar(
                documento.hogar_id, documento.visibilidad, documento.subido_por_id, cambiados, vectores, modelo
            )
            sobran = sorted(set(guardadas) - {t.clave for t in trozos})
            self.indice.borrar(sobran)
            documento.indexado(len(paginas))
            self.documentos.guardar(documento)
        embebidos = len(cambiados) if vectores is not None else 0
        return IndexarDocumentoOutputDTO(
            documento.estado.value, len(trozos), len(cambiados), embebidos, len(sobran), modelo
        )

    def _ilegible(self, entrada: IndexarDocumentoInputDTO, motivo: str) -> IndexarDocumentoOutputDTO:
        with self.uow:
            documento = self.documentos.obtener(entrada.hogar_id, entrada.documento_id, bloquear=True)
            self.indice.borrar_documento(documento.id)  # lo de una versión anterior ya no vale
            documento.ilegible(motivo)
            self.documentos.guardar(documento)
        return IndexarDocumentoOutputDTO(documento.estado.value, 0, 0, 0, 0, "")

    def _vectores(self, cambiados, modelo: str):
        """Los vectores de los trozos que han cambiado, o None (sin modelo, o sin servicio: se encuentran por texto, y
        se completan la próxima vez). Devuelve también el modelo con el que se guardan ("" si no hay vectores)."""
        if not cambiados or not modelo:
            return None, modelo
        try:
            return self.embeddings.documentos([t.para_indexar for t in cambiados]), modelo
        except EmbeddingsNoDisponiblesException:
            return None, ""

    def _modelo(self) -> str:
        if self.embeddings is None:
            return ""
        try:
            return self.embeddings.modelo
        except EmbeddingsNoDisponiblesException:
            return ""
