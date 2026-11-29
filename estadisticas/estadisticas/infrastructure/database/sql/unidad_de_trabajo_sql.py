# estadisticas/infrastructure/database/sql/unidad_de_trabajo_sql.py — IUnidadDeTrabajo con SQLAlchemy (módulo 89)
#
# El «cómo» de la transacción: session_manager() la abre (o se une a la que ya esté abierta) y la sesión se reparte a
# los repositories del use case, los que container.py le pasa al crearla. La lista es explícita y tipada.
from contextlib import AbstractAsyncContextManager

from estadisticas.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from estadisticas.infrastructure.database.sql.repositories.i_database_repository_sql import IDatabaseRepositorySQL
from estadisticas.infrastructure.database.sql.session_context import current_session
from estadisticas.infrastructure.database.sql.session_manager import session_manager


class UnidadDeTrabajoSQL(IUnidadDeTrabajo):
    def __init__(self, *repositorios: IDatabaseRepositorySQL):
        self._repositorios = repositorios
        self._abiertas: list[AbstractAsyncContextManager] = []  # una por `async with` anidado

    async def __aenter__(self) -> "UnidadDeTrabajoSQL":
        transaccion = session_manager()
        sesion = await transaccion.__aenter__()
        self._abiertas.append(transaccion)
        for repositorio in self._repositorios:
            repositorio.set_session(sesion)
        return self

    async def __aexit__(self, *excepcion) -> None:
        await self._abiertas.pop().__aexit__(*excepcion)  # COMMIT o ROLLBACK, si la abrió ella

    def savepoint(self) -> AbstractAsyncContextManager:
        sesion = current_session.get()
        if sesion is None:
            raise RuntimeError("savepoint() fuera de la unidad de trabajo")
        return sesion.begin_nested()  # SAVEPOINT … RELEASE / ROLLBACK TO SAVEPOINT
