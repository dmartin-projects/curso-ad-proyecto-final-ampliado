# maquetador/infrastructure/telemetry/registro.py — los logs del servicio, en texto o en JSON (módulo 124)
#
# LOG_FORMAT=json (producción, como Django): una línea JSON por log con los campos de Django y los mismos nombres:
# asctime, levelname, name, trace_id, span_id, trabajo_id y message (y exc_info si hay excepción). Con el trace_id,
# de una línea en Loki se salta a su traza en Tempo; con el trabajo_id (el correlation_id de los mensajes de la cola),
# se sigue un encargo por todas las trazas por las que pasa. Sin la variable, texto, para leerlo en la consola.
# Solo la biblioteca estándar: es un formateador de veinte líneas, no merece una dependencia.
import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from opentelemetry import trace

trabajo_id_var: ContextVar[str] = ContextVar("trabajo_id", default="-")


@contextmanager
def con_trabajo(trabajo_id: str | None) -> Iterator[None]:
    """Mientras dura el bloque, los logs de esta tarea de asyncio (o este hilo) llevan ese trabajo_id."""
    token = trabajo_id_var.set(trabajo_id or "-")
    try:
        yield
    finally:
        trabajo_id_var.reset(token)


def correlacion() -> dict:
    """El trace_id y el span_id del span en curso (o «-») y el trabajo en curso.

    Los formateadores lo calculan al escribir la línea, sin dejarlo en el registro: el log que sale por OTLP ya lleva su
    trace_id y su span_id, y un atributo con el mismo nombre los pisaría en Loki (como en Django, que los llama traza
    y span en el registro)."""
    contexto = trace.get_current_span().get_span_context()
    return {
        "trace_id": format(contexto.trace_id, "032x") if contexto.is_valid else "-",
        "span_id": format(contexto.span_id, "016x") if contexto.is_valid else "-",
        "trabajo_id": trabajo_id_var.get(),
    }


class FormatoTexto(logging.Formatter):
    def __init__(self):
        super().__init__("%(asctime)s %(levelname)s %(name)s [%(trace_id)s] [%(trabajo_id)s] %(message)s")

    def formatMessage(self, record: logging.LogRecord) -> str:  # noqa: N802 — el nombre de logging
        return self._style._fmt % (record.__dict__ | correlacion())


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        datos = {"asctime": self.formatTime(record), "levelname": record.levelname, "name": record.name}
        datos |= correlacion()
        datos["message"] = record.getMessage()
        if record.exc_info:
            datos["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(datos, ensure_ascii=False)


class ConTrabajo(logging.Filter):
    """Para el handler de OTLP: el trabajo_id como atributo del log (en Loki se busca por él)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trabajo_id = trabajo_id_var.get()
        return True


def configurar_logs(formato: str | None = None) -> None:
    """El handler de la raíz con su formato (LOG_FORMAT: texto o json). Una vez, al arrancar el proceso, antes de
    telemetria.configurar() (que añade el de OTLP)."""
    manejador = logging.StreamHandler()
    json_ = (formato or os.environ.get("LOG_FORMAT", "texto")) == "json"
    manejador.setFormatter(FormatoJson() if json_ else FormatoTexto())
    logging.basicConfig(level=logging.INFO, handlers=[manejador], force=True)
    # httpx escribe cada petición en INFO con la URL entera: la de subida del PDF es una URL prefirmada (con su firma,
    # una credencial de 15 minutos) y la del JWKS no aporta nada. Sus avisos y errores siguen saliendo
    logging.getLogger("httpx").setLevel(logging.WARNING)
