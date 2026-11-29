# estadisticas/infrastructure/database/repositories/progreso_query_service_sql.py — IProgresoQueryService con
# SQLAlchemy (módulo 89; la consulta, del módulo 85)
from datetime import datetime

from sqlalchemy import func, select

from estadisticas.domain.repositories.i_progreso_query_service import IProgresoQueryService
from estadisticas.infrastructure.database.models.progreso_model import ProgresoModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class ProgresoQueryServiceSQL(IDatabaseRepositorySQL, IProgresoQueryService):
    async def ultimo_evento(self) -> datetime | None:
        return await self.sesion.scalar(select(func.max(ProgresoModel.marca)))
