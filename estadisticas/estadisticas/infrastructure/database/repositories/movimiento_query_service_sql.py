# estadisticas/infrastructure/database/repositories/movimiento_query_service_sql.py — IMovimientoQueryService con
# SQLAlchemy (módulo 89; las consultas, del módulo 85)
#
# SQLAlchemy agrupa y suma en PostgreSQL y devuelve read models del dominio. La aritmética de fechas (qué meses,
# cuántos martes, hasta hoy) es del dominio (domain/vo/periodo.py), que se prueba sin base de datos.
from decimal import Decimal

from sqlalchemy import Integer, case, cast, extract, func, select

from estadisticas.domain.read_models.mes_de_tendencia import MesDeTendencia
from estadisticas.domain.read_models.mes_sin_revisar import MesSinRevisar
from estadisticas.domain.repositories.i_movimiento_query_service import IMovimientoQueryService
from estadisticas.domain.repositories.queries.periodo_del_hogar_query import PeriodoDelHogarQuery
from estadisticas.domain.vo.mes import Mes
from estadisticas.infrastructure.database.models.movimiento_model import MovimientoModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL

_mes = func.date_trunc("month", MovimientoModel.fecha).label("mes")
_gastos = func.coalesce(func.sum(case((MovimientoModel.importe < 0, -MovimientoModel.importe), else_=0)), 0)


def _en_periodo(query: PeriodoDelHogarQuery):
    return (
        MovimientoModel.hogar_id == query.hogar_id,
        MovimientoModel.fecha >= query.periodo.desde,
        MovimientoModel.fecha < query.periodo.antes_de,
    )


class MovimientoQueryServiceSQL(IDatabaseRepositorySQL, IMovimientoQueryService):
    async def tendencia(self, query: PeriodoDelHogarQuery) -> list[MesDeTendencia]:
        ingresos = func.coalesce(func.sum(case((MovimientoModel.importe > 0, MovimientoModel.importe), else_=0)), 0)
        consulta = select(_mes, _gastos, ingresos).where(*_en_periodo(query)).group_by(_mes)
        filas = (await self.sesion.execute(consulta)).all()
        por_mes = {Mes.de(f.mes): (Decimal(f[1]), Decimal(f[2])) for f in filas}
        meses = []
        for m in query.periodo.meses():  # todos los meses, también los que no tienen movimientos (para el gráfico)
            gastos, ingresos = por_mes.get(m, (Decimal("0"), Decimal("0")))
            meses.append(MesDeTendencia(mes=str(m), gastos=gastos, ingresos=ingresos, ahorro=ingresos - gastos))
        return meses

    async def gasto_por_dia_de_la_semana(self, query: PeriodoDelHogarQuery) -> dict[int, Decimal]:
        dia = cast(extract("isodow", MovimientoModel.fecha), Integer).label("dia")
        consulta = (
            select(dia, func.sum(-MovimientoModel.importe))
            .where(*_en_periodo(query), MovimientoModel.importe < 0)
            .group_by(dia)
        )
        return dict((await self.sesion.execute(consulta)).all())

    async def sin_revisar(self, query: PeriodoDelHogarQuery) -> list[MesSinRevisar]:
        consulta = (
            select(_mes, func.count(), _gastos)
            .where(*_en_periodo(query), MovimientoModel.revisado.is_(False))
            .group_by(_mes)
        )
        filas = (await self.sesion.execute(consulta)).all()
        por_mes = {Mes.de(f.mes): (f[1], Decimal(f[2])) for f in filas}
        meses = []
        for m in query.periodo.meses():
            n, gastos = por_mes.get(m, (0, Decimal("0")))
            meses.append(MesSinRevisar(mes=str(m), movimientos=n, gastos=gastos))
        return meses
