# asistente/infrastructure/database/repositories/documento_command_repository_orm.py (módulo 100b)
from django.db.models import Q

from asistente.domain.bo.documento_del_hogar import DocumentoDelHogar
from asistente.domain.enums.estado_de_documento import EstadoDeDocumento
from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from asistente.infrastructure.database.models.documento_del_hogar_model import DocumentoDelHogar as DocumentoModel

CAMPOS = ("nombre", "tipo", "formato", "visibilidad", "ruta", "huella", "tamano", "estado", "motivo", "paginas")


class DocumentoCommandRepositoryORM(IDocumentoCommandRepository):
    def obtener(self, hogar_id, documento_id, bloquear=False):
        filas = DocumentoModel.objects.filter(pk=documento_id, hogar_id=hogar_id)
        f = (filas.select_for_update() if bloquear else filas).first()
        if f is None:
            raise DocumentoNoEncontradoException()
        return _bo(f)

    def con_huella(self, hogar_id, huella, usuario_id):
        f = (
            DocumentoModel.objects.filter(hogar_id=hogar_id, huella=huella)
            .filter(Q(visibilidad=VisibilidadDeDocumento.HOGAR) | Q(subido_por_id=usuario_id))
            .first()
        )
        return _bo(f) if f is not None else None

    def guardar(self, documento):
        datos = {c: str(v) if hasattr(v, "value") else v for c in CAMPOS for v in [getattr(documento, c)]}
        if documento.id is None:
            fila = DocumentoModel.objects.create(
                hogar_id=documento.hogar_id, subido_por_id=documento.subido_por_id, creado=documento.creado, **datos
            )
            documento.id = fila.pk
        else:
            DocumentoModel.objects.filter(pk=documento.id).update(**datos)

    def eliminar(self, documento):
        DocumentoModel.objects.filter(pk=documento.id).delete()  # y sus trozos (CASCADE)

    def contar(self, hogar_id):
        return DocumentoModel.objects.filter(hogar_id=hogar_id).count()

    def todos(self):
        return list(DocumentoModel.objects.order_by("id").values_list("hogar_id", "id"))

    def privados_de(self, usuario_id):
        filas = DocumentoModel.objects.filter(subido_por_id=usuario_id, visibilidad=VisibilidadDeDocumento.PRIVADO)
        return [_bo(f) for f in filas.order_by("id")]


def _bo(f: DocumentoModel) -> DocumentoDelHogar:
    return DocumentoDelHogar(
        hogar_id=f.hogar_id,
        subido_por_id=f.subido_por_id,
        nombre=f.nombre,
        tipo=TipoDeDocumento(f.tipo),
        formato=FormatoDeDocumento(f.formato),
        visibilidad=VisibilidadDeDocumento(f.visibilidad),
        ruta=f.ruta,
        huella=f.huella,
        tamano=f.tamano,
        creado=f.creado,
        estado=EstadoDeDocumento(f.estado),
        motivo=f.motivo,
        paginas=f.paginas,
        id=f.pk,
    )
