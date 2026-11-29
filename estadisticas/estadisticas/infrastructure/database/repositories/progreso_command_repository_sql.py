# estadisticas/infrastructure/database/repositories/progreso_command_repository_sql.py — IProgresoCommandRepository
# con SQLAlchemy y PostgreSQL (módulo 89; la sentencia, del módulo 85)
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from estadisticas.domain.repositories.i_progreso_command_repository import IProgresoCommandRepository
from estadisticas.infrastructure.database.models.progreso_model import ProgresoModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class ProgresoCommandRepositorySQL(IDatabaseRepositorySQL, IProgresoCommandRepository):
    async def guardar(self, topic: str, particion: int, offset: int, marca: datetime) -> None:
        fila = insert(ProgresoModel).values(topic=topic, particion=particion, offset=offset, marca=marca)
        await self.sesion.execute(fila.on_conflict_do_update(index_elements=["topic", "particion"], set_=fila.excluded))

    async def vaciar(self) -> None:
        await self.sesion.execute(text("TRUNCATE progreso"))
