# asistente/tests/fakes/documento_repositorio_fake.py (módulo 100b)
import copy

from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.read_models.documento_listado import DocumentoListado
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from asistente.domain.repositories.i_documento_query_service import IDocumentoQueryService


class DocumentoRepositorioFake(IDocumentoCommandRepository, IDocumentoQueryService):
    def __init__(self):
        self.documentos: dict = {}

    def obtener(self, hogar_id, documento_id, bloquear=False):
        d = self.documentos.get(documento_id)
        if d is None or d.hogar_id != hogar_id:
            raise DocumentoNoEncontradoException()
        return copy.copy(d)  # como el ORM: un cambio sin guardar no se queda

    def con_huella(self, hogar_id, huella, usuario_id):
        return next(
            (
                copy.copy(d)
                for d in self.documentos.values()
                if d.hogar_id == hogar_id and d.huella == huella and d.puede_verlo(usuario_id)
            ),
            None,
        )

    def guardar(self, documento):
        if documento.id is None:
            documento.id = max(self.documentos, default=0) + 1
        self.documentos[documento.id] = copy.copy(documento)

    def eliminar(self, documento):
        self.documentos.pop(documento.id, None)

    def contar(self, hogar_id):
        return sum(d.hogar_id == hogar_id for d in self.documentos.values())

    def todos(self):
        return [(d.hogar_id, d.id) for d in self.documentos.values()]

    def privados_de(self, usuario_id):
        return [
            copy.copy(d)
            for d in self.documentos.values()
            if d.subido_por_id == usuario_id and d.visibilidad == VisibilidadDeDocumento.PRIVADO
        ]

    def listar(self, lector):
        return [
            DocumentoListado(
                d.id,
                d.nombre,
                d.tipo.value,
                d.formato.value,
                d.visibilidad.value,
                d.estado.value,
                d.motivo,
                d.paginas,
                d.tamano,
                d.subido_por_id,
                "",
                d.creado,
            )
            for d in self.documentos.values()
            if d.hogar_id == lector.hogar_id
            and (d.visibilidad == VisibilidadDeDocumento.HOGAR or d.subido_por_id == lector.usuario_id)
        ]
