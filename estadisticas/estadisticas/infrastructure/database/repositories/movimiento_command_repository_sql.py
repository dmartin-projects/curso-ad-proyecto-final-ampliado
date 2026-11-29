# estadisticas/infrastructure/database/repositories/movimiento_command_repository_sql.py — IMovimientoCommandRepository
# con SQLAlchemy y PostgreSQL (módulo 89; las sentencias, del módulo 85)
from dataclasses import asdict

from sqlalchemy import delete, literal, select, text
from sqlalchemy.dialects.postgresql import insert

from estadisticas.domain.bo.movimiento import Movimiento
from estadisticas.domain.repositories.i_movimiento_command_repository import IMovimientoCommandRepository
from estadisticas.infrastructure.database import versiones_borradas
from estadisticas.infrastructure.database.guardado import ejecutar_escritura
from estadisticas.infrastructure.database.models.movimiento_model import MovimientoModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class MovimientoCommandRepositorySQL(IDatabaseRepositorySQL, IMovimientoCommandRepository):
    async def guardar(self, movimiento: Movimiento) -> bool:
        fila = asdict(movimiento)
        # INSERT … ON CONFLICT DO UPDATE … WHERE: un "upsert" que solo pisa la fila si el evento es más nuevo. El
        # INSERT sale de un SELECT con la condición de que no se haya borrado en esa versión o después: un mensaje
        # anterior que llegue tras su tombstone no resucita el movimiento
        columnas = [getattr(MovimientoModel, k) for k in fila]
        valores = select(*(literal(v, c.type) for v, c in zip(fila.values(), columnas, strict=True))).where(
            versiones_borradas.sin_borrar_despues("movimiento", str(movimiento.id), movimiento.version)
        )
        sentencia = insert(MovimientoModel).from_select(list(fila), valores)
        sentencia = sentencia.on_conflict_do_update(
            index_elements=[MovimientoModel.id],
            set_={k: getattr(sentencia.excluded, k) for k in fila if k != "id"},
            where=MovimientoModel.version < sentencia.excluded.version,
        ).returning(MovimientoModel.id)
        # RETURNING y no rowcount: en un upsert, el rowcount que da SQLAlchemy es -1 ("no lo sé")
        return (await ejecutar_escritura(self.sesion, sentencia)).first() is not None

    async def eliminar(self, movimiento_id: int, version: int) -> bool:
        sentencia = delete(MovimientoModel).where(
            MovimientoModel.id == movimiento_id, MovimientoModel.version < version
        )
        borrado = (await ejecutar_escritura(self.sesion, sentencia)).rowcount > 0
        await versiones_borradas.anotar(self.sesion, "movimiento", str(movimiento_id), version)  # aunque no existiera
        return borrado

    async def vaciar(self) -> None:
        await self.sesion.execute(text("TRUNCATE movimientos"))
        await versiones_borradas.vaciar(self.sesion, "movimiento")
