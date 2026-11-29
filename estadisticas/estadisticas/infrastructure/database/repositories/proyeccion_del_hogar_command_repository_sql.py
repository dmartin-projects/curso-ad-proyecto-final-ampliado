# estadisticas/infrastructure/database/repositories/proyeccion_del_hogar_command_repository_sql.py — borrar la
# proyección de un hogar (ejercicio 1 del módulo 119)
#
# Sin anotar versiones borradas: es una purga (el hogar ya no existe en Gastos), no un evento más. Un evento antiguo
# que llegara después lo volvería a crear: en una empresa, una saga de borrado lo cierra con un evento de Django.
from sqlalchemy import delete

from estadisticas.domain.repositories.i_proyeccion_del_hogar_command_repository import (
    IProyeccionDelHogarCommandRepository,
)
from estadisticas.infrastructure.database.models.membresia_model import MembresiaModel
from estadisticas.infrastructure.database.models.movimiento_model import MovimientoModel
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL


class ProyeccionDelHogarCommandRepositorySQL(IDatabaseRepositorySQL, IProyeccionDelHogarCommandRepository):
    async def borrar(self, hogar_id: int) -> tuple[int, int]:
        movimientos = await self.sesion.execute(delete(MovimientoModel).where(MovimientoModel.hogar_id == hogar_id))
        membresias = await self.sesion.execute(delete(MembresiaModel).where(MembresiaModel.hogar_id == hogar_id))
        return movimientos.rowcount, membresias.rowcount
