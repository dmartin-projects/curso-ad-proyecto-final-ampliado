# estadisticas/infrastructure/database/sql/session_manager.py — abrir una transacción o unirse a la abierta (módulo 89)
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from estadisticas.infrastructure.database.sql.session_context import current_session
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import fabrica_de_sesiones


@asynccontextmanager
async def session_manager() -> AsyncIterator[AsyncSession]:
    """La sesión de la transacción en curso, si la hay: lo de dentro va en ESA transacción, y la confirma quien la
    abrió. Si no la hay, una nueva: COMMIT al salir sin excepción, ROLLBACK con ella, y la conexión vuelve al pool."""
    actual = current_session.get()
    if actual is not None:
        yield actual
        return
    async with fabrica_de_sesiones()() as sesion, sesion.begin():
        marca = current_session.set(sesion)
        try:
            yield sesion
        finally:
            current_session.reset(marca)
