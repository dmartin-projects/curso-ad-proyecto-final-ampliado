# estadisticas/infrastructure/telemetry/registro.py — los logs del servicio, en texto o en JSON (módulo 124)
#
# LOG_FORMAT=json (producción, como Django): una línea JSON por log con los campos de Django y los mismos nombres:
# asctime, levelname, name, trace_id, span_id y message (y exc_info si hay excepción). Con el trace_id, de una línea en
# Loki se salta a su traza en Tempo, que empieza en Django (la petición, la tarea del informe o la publicación del
# relay). El trabajo_id de Django y del maquetador no está: estadísticas no atiende encargos. Sin la variable, texto,
# para leerlo en la consola.
# Solo la biblioteca estándar: es un formateador de veinte líneas, no merece una dependencia.
import json
import logging
import os

from opentelemetry import trace


def correlacion() -> dict:
    """El trace_id y el span_id del span en curso (o «-»).

    Los formateadores lo calculan al escribir la línea, sin dejarlo en el registro: el log que sale por OTLP ya lleva su
    trace_id y su span_id, y un atributo con el mismo nombre los pisaría en Loki (como en Django, que los llama traza
    y span en el registro)."""
    contexto = trace.get_current_span().get_span_context()
    return {
        "trace_id": format(contexto.trace_id, "032x") if contexto.is_valid else "-",
        "span_id": format(contexto.span_id, "016x") if contexto.is_valid else "-",
    }


class FormatoTexto(logging.Formatter):
    def __init__(self):
        super().__init__("%(asctime)s %(levelname)s %(name)s [%(trace_id)s] %(message)s")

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
