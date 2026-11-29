# estadisticas/infrastructure/database/repositories/sesion_cerrada_command_repository_sql.py —
# ISesionCerradaCommandRepository con SQLAlchemy y PostgreSQL (módulo 92)
from datetime import datetime

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert

from estadisticas.domain.repositories.i_sesion_cerrada_command_repository import ISesionCerradaCommandRepository
from estadisticas.infrastructure.database.guardado import ejecutar_escritura
from estadisticas.infrastructure.database.models.sesion_cerrada_model import SesionCerradaModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class SesionCerradaCommandRepositorySQL(IDatabaseRepositorySQL, ISesionCerradaCommandRepository):
    async def guardar(self, sid: str, hasta: datetime) -> bool:
        # Las que ya han caducado sobran: la tabla se queda en las de los últimos minutos
        await ejecutar_escritura(self.sesion, delete(SesionCerradaModel).where(SesionCerradaModel.hasta < func.now()))
        sentencia = insert(SesionCerradaModel).values(sid=sid, hasta=hasta)
        sentencia = sentencia.on_conflict_do_update(  # cerrada dos veces (un reintento del relay): la fecha mayor
            index_elements=[SesionCerradaModel.sid],
            set_={"hasta": func.greatest(SesionCerradaModel.hasta, sentencia.excluded.hasta)},
        )
        await ejecutar_escritura(self.sesion, sentencia)
        return True
