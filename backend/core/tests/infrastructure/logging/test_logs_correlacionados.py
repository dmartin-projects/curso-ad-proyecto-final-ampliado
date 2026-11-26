"""Los logs en JSON con la traza y el trabajo en curso (módulo 124): los mismos nombres de campo que el maquetador y
estadísticas (trace_id, span_id, trabajo_id), para buscar en Loki con una sola consulta."""

import io
import json
import logging

from django.conf import settings
from opentelemetry import trace
from pythonjsonlogger.json import JsonFormatter

from core.infrastructure.logging.correlacion import con_trabajo
from core.infrastructure.logging.request_id import RequestIdFilter


def linea_json(mensaje: str) -> dict:
    """La línea que escribe el handler de consola de LOGGING con el formateador json (el de producción)."""
    formato = {k: v for k, v in settings.LOGGING["formatters"]["json"].items() if k != "()"}
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(JsonFormatter(**formato))
    manejador.addFilter(RequestIdFilter())
    registro = logging.getLogger("informes.prueba.json")
    registro.addHandler(manejador)
    registro.propagate = False
    try:
        registro.warning(mensaje)
    finally:
        registro.removeHandler(manejador)
    return json.loads(salida.getvalue())


def test_fuera_de_una_traza_y_de_un_trabajo():
    datos = linea_json("sin nada")
    assert (datos["trace_id"], datos["span_id"], datos["trabajo_id"], datos["message"]) == ("-", "-", "-", "sin nada")
    assert "traza" not in datos and "span" not in datos  # en el JSON, con los nombres de los otros servicios


def test_con_la_traza_y_el_trabajo(telemetria):
    with trace.get_tracer("pruebas").start_as_current_span("encargo") as span, con_trabajo("t-42"):
        datos = linea_json("maquetado")
    contexto = span.get_span_context()
    assert datos["trace_id"] == f"{contexto.trace_id:032x}" and datos["span_id"] == f"{contexto.span_id:016x}"
    assert datos["trabajo_id"] == "t-42" and datos["request_id"] == "-"


def test_el_trabajo_se_acaba_con_su_bloque():
    from core.infrastructure.logging.correlacion import trabajo_id_var

    with con_trabajo("t-1"):
        with con_trabajo("t-2"):
            assert trabajo_id_var.get() == "t-2"
        assert trabajo_id_var.get() == "t-1"
    assert trabajo_id_var.get() == "-"
