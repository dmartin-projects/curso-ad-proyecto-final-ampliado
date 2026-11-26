# core/infrastructure/logging/correlacion.py — el trabajo en curso en los logs (módulo 124)
#
# El trace_id es de UNA ejecución: el encargo, su reintento cinco minutos después y la respuesta que llega al cabo de
# una hora son trazas distintas. Lo que las une es el trabajo_id (el correlation_id de los mensajes de la cola): con él
# en cada línea, en Loki se sigue un informe de punta a punta aunque cruce tres trazas.
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

trabajo_id_var: ContextVar[str] = ContextVar("trabajo_id", default="-")


@contextmanager
def con_trabajo(trabajo_id: str | None) -> Iterator[None]:
    """Mientras dura el bloque, los logs de este hilo (o tarea de asyncio) llevan ese trabajo_id."""
    token = trabajo_id_var.set(trabajo_id or "-")
    try:
        yield
    finally:
        trabajo_id_var.reset(token)
