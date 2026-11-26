# informes/infrastructure/database/repositories/informe_query_service_orm.py — IInformeQueryService con el ORM (módulos 88
# y 122)
from django.db.models import Q

from finanzas.models import Movimiento as MovimientoModel
from hogares.models import Hogar as HogarModel
from informes.domain.read_models.informe_listado import InformeListado
from informes.domain.repositories.i_informe_query_service import IInformeQueryService
from informes.infrastructure.database.models.informe_mensual_model import EN_CURSO
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual as InformeMensualModel

# Módulo 122: un informe encargado por primera vez no tiene PDF todavía. Se lista y se descarga lo que tiene PDF (el
# de un regenerado en curso o fallido, el anterior); la API no cambia
CON_PDF = ~Q(archivo="")


def _a_read_model(i: InformeMensualModel) -> InformeListado:
    return InformeListado(i.pk, i.mes, i.archivo.name, i.tamano, i.generado_por_id, i.creado, i.actualizado)


class InformeQueryServiceORM(IInformeQueryService):
    def listar(self, hogar_id):
        return [_a_read_model(i) for i in InformeMensualModel.objects.filter(CON_PDF, hogar_id=hogar_id)]

    def detalle(self, hogar_id, mes):
        fila = InformeMensualModel.objects.filter(CON_PDF, hogar_id=hogar_id, mes=mes.inicio).first()
        return None if fila is None else _a_read_model(fila)

    def zonas_horarias(self):
        return list(HogarModel.objects.order_by().values_list("zona_horaria", flat=True).distinct())

    def hogares_sin_informe(self, mes, zona):
        con_movimientos = MovimientoModel.objects.del_mes(mes.inicio).values("hogar_id").distinct()
        # si Beat la lanza otra vez en la hora siguiente (o se reinicia), no se repite nada. Módulo 122: tampoco los que
        # tienen un encargo en curso; uno FALLIDO sin PDF sí se vuelve a encargar (su reserva se liberó al fallar)
        ya = InformeMensualModel.objects.filter(mes=mes.inicio).filter(CON_PDF | Q(estado__in=EN_CURSO))
        sin_informe = HogarModel.objects.filter(zona_horaria=zona, pk__in=con_movimientos).exclude(
            pk__in=ya.values("hogar_id")
        )
        return list(sin_informe.values_list("pk", flat=True))

    def destinatarios(self, informe_id):
        informe = InformeMensualModel.objects.get(pk=informe_id)
        return list(informe.hogar.membresias.filter(usuario__is_active=True).values_list("usuario_id", flat=True))
