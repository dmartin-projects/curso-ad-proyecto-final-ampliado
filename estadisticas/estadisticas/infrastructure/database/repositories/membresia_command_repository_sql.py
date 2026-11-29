# estadisticas/infrastructure/database/repositories/membresia_command_repository_sql.py — IMembresiaCommandRepository
# con SQLAlchemy y PostgreSQL (módulo 89; las sentencias, del módulo 85)
from dataclasses import asdict

from sqlalchemy import delete, literal, select, text
from sqlalchemy.dialects.postgresql import insert

from estadisticas.domain.bo.membresia import Membresia
from estadisticas.domain.repositories.i_membresia_command_repository import IMembresiaCommandRepository
from estadisticas.infrastructure.database import versiones_borradas
from estadisticas.infrastructure.database.guardado import ejecutar_escritura
from estadisticas.infrastructure.database.models.membresia_model import MembresiaModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class MembresiaCommandRepositorySQL(IDatabaseRepositorySQL, IMembresiaCommandRepository):
    async def guardar(self, membresia: Membresia) -> bool:
        fila = asdict(membresia)
        clave = f"{membresia.hogar_id}:{membresia.usuario_id}"
        columnas = [getattr(MembresiaModel, k) for k in fila]
        valores = select(*(literal(v, c.type) for v, c in zip(fila.values(), columnas, strict=True))).where(
            versiones_borradas.sin_borrar_despues("membresia", clave, membresia.version)  # como los movimientos
        )
        sentencia = insert(MembresiaModel).from_select(list(fila), valores)
        sentencia = sentencia.on_conflict_do_update(
            index_elements=[MembresiaModel.hogar_id, MembresiaModel.usuario_id],
            set_={"rol": sentencia.excluded.rol, "version": sentencia.excluded.version},
            where=MembresiaModel.version < sentencia.excluded.version,
        ).returning(MembresiaModel.hogar_id)
        return (await ejecutar_escritura(self.sesion, sentencia)).first() is not None

    async def eliminar(self, hogar_id: int, usuario_id: int, version: int) -> bool:
        sentencia = delete(MembresiaModel).where(
            MembresiaModel.hogar_id == hogar_id,
            MembresiaModel.usuario_id == usuario_id,
            MembresiaModel.version < version,
        )
        borrada = (await ejecutar_escritura(self.sesion, sentencia)).rowcount > 0
        await versiones_borradas.anotar(self.sesion, "membresia", f"{hogar_id}:{usuario_id}", version)
        return borrada

    async def vaciar(self) -> None:
        await self.sesion.execute(text("TRUNCATE membresias"))
        await versiones_borradas.vaciar(self.sesion, "membresia")
