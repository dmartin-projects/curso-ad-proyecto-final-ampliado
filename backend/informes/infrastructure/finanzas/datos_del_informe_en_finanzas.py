# informes/infrastructure/finanzas/datos_del_informe_en_finanzas.py — IDatosDelInforme con finanzas (módulo 88)
#
# Lee con los query services de finanzas (el lado de lectura se puede compartir) y con el modelo de hogares, y lo
# traduce a los read models de los informes. Es la única pieza de informes que conoce finanzas por dentro
# (anti-corruption layer).
from finanzas.domain.repositories.queries.dashboard_query import DashboardQuery
from finanzas.infrastructure.database.repositories.dashboard_query_service_orm import DashboardQueryServiceORM
from finanzas.infrastructure.database.repositories.movimiento_query_service_orm import MovimientoQueryServiceORM
from hogares.models import Hogar as HogarModel
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.domain.read_models.datos_del_informe import (
    CategoriaDelInforme,
    DatosDelInforme,
    MovimientoDelInforme,
    PresupuestoDelInforme,
    ResumenDelInforme,
)


class DatosDelInformeEnFinanzas(IDatosDelInforme):
    def del_mes(self, hogar_id, mes):
        # los mismos números que el dashboard (módulo 77): el query service de finanzas
        d = DashboardQueryServiceORM().resumen(DashboardQuery(hogar_id, mes))
        resumen = ResumenDelInforme(
            mes=d.mes,
            gastos=d.gastos,
            ingresos=d.ingresos,
            balance=d.balance,
            variacion=d.variacion,
            por_categoria=tuple(CategoriaDelInforme(c.nombre, c.color, c.total, c.porcentaje) for c in d.por_categoria),
            presupuestos=tuple(
                PresupuestoDelInforme(p.categoria, p.importe, p.gastado, p.porcentaje) for p in d.presupuestos
            ),
        )
        movimientos = tuple(  # del_mes() los da ordenados por la categoría
            MovimientoDelInforme(m.fecha, m.concepto, m.cuenta, m.importe, m.categoria)
            for m in MovimientoQueryServiceORM().del_mes(hogar_id, mes)
        )
        nombre = HogarModel.objects.values_list("nombre", flat=True).get(pk=hogar_id)
        return DatosDelInforme(hogar=nombre, resumen=resumen, movimientos=movimientos)
