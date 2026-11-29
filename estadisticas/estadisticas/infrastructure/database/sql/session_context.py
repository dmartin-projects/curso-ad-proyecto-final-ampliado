# estadisticas/infrastructure/database/sql/session_context.py — la sesión de la transacción en curso (módulo 89)
#
# Una ContextVar y no una variable global: cada petición de la API es su propia tarea de asyncio, y cada tarea ve
# solo su valor. Dos peticiones a la vez nunca comparten sesión.
from contextvars import ContextVar

from sqlalchemy.ext.asyncio import AsyncSession

current_session: ContextVar[AsyncSession | None] = ContextVar("current_session", default=None)
