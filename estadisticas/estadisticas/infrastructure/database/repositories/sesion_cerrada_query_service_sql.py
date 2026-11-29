# estadisticas/infrastructure/database/repositories/sesion_cerrada_query_service_sql.py —
# ISesionCerradaQueryService con SQLAlchemy (módulo 92)
from sqlalchemy import exists, func, select

from estadisticas.domain.repositories.i_sesion_cerrada_query_service import ISesionCerradaQueryService
from estadisticas.infrastructure.database.models.sesion_cerrada_model import SesionCerradaModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class SesionCerradaQueryServiceSQL(IDatabaseRepositorySQL, ISesionCerradaQueryService):
    async def cerrada(self, sid: str) -> bool:
        consulta = exists().where(SesionCerradaModel.sid == sid, SesionCerradaModel.hasta > func.now())
        return bool(await self.sesion.scalar(select(consulta)))
