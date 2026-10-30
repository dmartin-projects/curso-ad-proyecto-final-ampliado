# asistente/tests/documentos/casa_con_documentos.py — los use cases de documentos, sobre fakes (módulo 100b)
from asistente.application.borrar_documento_use_case.borrar_documento_use_case import BorrarDocumentoUseCase
from asistente.application.cambiar_documento_use_case.cambiar_documento_use_case import CambiarDocumentoUseCase
from asistente.application.documentos.buscador_de_documentos import BuscadorDeDocumentos
from asistente.application.indexar_documento_use_case.dtos.indexar_documento_input_dto import IndexarDocumentoInputDTO
from asistente.application.indexar_documento_use_case.indexar_documento_use_case import IndexarDocumentoUseCase
from asistente.application.listar_documentos_use_case.listar_documentos_use_case import ListarDocumentosUseCase
from asistente.application.obtener_documento_use_case.obtener_documento_use_case import ObtenerDocumentoUseCase
from asistente.application.subir_documento_use_case.dtos.subir_documento_input_dto import SubirDocumentoInputDTO
from asistente.application.subir_documento_use_case.subir_documento_use_case import SubirDocumentoUseCase
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.tests.fakes.almacen_de_archivos_fake import AlmacenDeArchivosFake
from asistente.tests.fakes.documento_repositorio_fake import DocumentoRepositorioFake
from asistente.tests.fakes.embeddings_fake import EmbeddingsFake
from asistente.tests.fakes.extractor_de_texto_fake import ExtractorDeTextoFake
from asistente.tests.fakes.indice_de_documentos_fake import IndiceDeDocumentosFake
from asistente.tests.fakes.mundo import reloj
from asistente.tests.fakes.programador_de_indexado_fake import ProgramadorDeIndexadoFake
from core.domain.enums.rol import Rol
from core.domain.vo.actor import Actor
from core.tests.fakes.unidad_de_trabajo_fake import UnidadDeTrabajoFake

HOGAR, OTRO_HOGAR = 3, 4
ANA, LUIS, EVA = 7, 8, 9  # Ana administra; Luis es miembro; Eva es de OTRO hogar
ACTORES = {ANA: Actor(ANA, Rol.ADMIN), LUIS: Actor(LUIS, Rol.MIEMBRO), EVA: Actor(EVA, Rol.ADMIN)}


class CasaConDocumentos:
    def __init__(self, embeddings: EmbeddingsFake | None = None):
        self.documentos, self.indice = DocumentoRepositorioFake(), IndiceDeDocumentosFake()
        self.almacen, self.programador = AlmacenDeArchivosFake(), ProgramadorDeIndexadoFake()
        self.embeddings = embeddings
        self.uow = UnidadDeTrabajoFake(self.documentos, self.indice)
        comunes = {"documentos": self.documentos, "uow": self.uow}
        self.subir_ = SubirDocumentoUseCase(
            **comunes, almacen=self.almacen, programador=self.programador, reloj=reloj()
        )
        self.indexar_ = IndexarDocumentoUseCase(
            **comunes, almacen=self.almacen, extractor=ExtractorDeTextoFake(), indice=self.indice, embeddings=embeddings
        )
        self.cambiar = CambiarDocumentoUseCase(**comunes, indice=self.indice, programador=self.programador)
        self.borrar = BorrarDocumentoUseCase(**comunes, indice=self.indice, almacen=self.almacen)
        self.listar = ListarDocumentosUseCase(consultas=self.documentos)
        self.obtener = ObtenerDocumentoUseCase(documentos=self.documentos, almacen=self.almacen)
        self.buscador = BuscadorDeDocumentos(indice=self.indice, embeddings=embeddings)
        self.indice.tipo_de = lambda documento_id: self.documentos.documentos[documento_id].tipo  # ejercicio 1

    def subir(
        self,
        quien: int,
        texto: str,
        nombre: str = "Contrato",
        privado: bool = False,
        hogar: int = HOGAR,
        tipo: TipoDeDocumento = TipoDeDocumento.OTRO,
    ):
        visibilidad = VisibilidadDeDocumento.PRIVADO if privado else VisibilidadDeDocumento.HOGAR
        entrada = SubirDocumentoInputDTO(
            hogar, ACTORES[quien], nombre, "application/pdf", texto.encode(), tipo=tipo, visibilidad=visibilidad
        )
        return self.subir_.ejecutar(entrada)

    def indexar(self, documento_id: int, hogar: int = HOGAR, reconstruir: bool = False):
        return self.indexar_.ejecutar(IndexarDocumentoInputDTO(hogar, documento_id, reconstruir))

    def subir_e_indexar(self, quien: int, texto: str, **kw):
        subido = self.subir(quien, texto, **kw)
        self.indexar(subido.documento.id, hogar=kw.get("hogar", HOGAR))
        return subido.documento.id

    def reescribir(self, documento_id: int, texto: str):
        """El mismo documento con otro contenido (como si se hubiera corregido el extractor): para el incremental."""
        self.almacen.archivos[self.documentos.documentos[documento_id].ruta] = texto.encode()
