# asistente/infrastructure/database/repositories/documento_query_service_orm.py (módulo 100b)
from django.db.models import Q

from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.read_models.documento_listado import DocumentoListado
from asistente.domain.repositories.i_documento_query_service import IDocumentoQueryService
from asistente.infrastructure.database.models.documento_del_hogar_model import DocumentoDelHogar as DocumentoModel


class DocumentoQueryServiceORM(IDocumentoQueryService):
    def listar(self, lector):
        filas = (
            DocumentoModel.objects.filter(hogar_id=lector.hogar_id)
            .filter(Q(visibilidad=VisibilidadDeDocumento.HOGAR) | Q(subido_por_id=lector.usuario_id))
            .select_related("subido_por")
        )
        return [
            DocumentoListado(
                id=f.pk,
                nombre=f.nombre,
                tipo=f.tipo,
                formato=f.formato,
                visibilidad=f.visibilidad,
                estado=f.estado,
                motivo=f.motivo,
                paginas=f.paginas,
                tamano=f.tamano,
                subido_por_id=f.subido_por_id,
                subido_por=(f.subido_por.get_full_name() or f.subido_por.email) if f.subido_por else "",
                creado=f.creado,
            )
            for f in filas
        ]
