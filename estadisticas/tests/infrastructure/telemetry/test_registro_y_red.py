"""Los logs de estadísticas en JSON con los nombres de Django (trace_id, span_id) y los nombres de las métricas RED,
los mismos en los tres servicios (módulo 124)."""

import io
import json
import logging

from opentelemetry import trace

from estadisticas.infrastructure.telemetry import red
from estadisticas.infrastructure.telemetry.registro import FormatoJson, FormatoTexto


def escribir(formateador) -> str:
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(formateador)
    registro = logging.getLogger("estadisticas.prueba")
    registro.addHandler(manejador)
    registro.propagate = False
    registro.setLevel(logging.INFO)
    try:
        registro.info("resumen-informe hogar=1")
    finally:
        registro.removeHandler(manejador)
    return salida.getvalue().strip()


def test_json_con_la_traza(telemetria):
    with trace.get_tracer("pruebas").start_as_current_span("GET resumen-informe") as span:
        datos = json.loads(escribir(FormatoJson()))
    contexto = span.get_span_context()
    assert (datos["trace_id"], datos["span_id"]) == (f"{contexto.trace_id:032x}", f"{contexto.span_id:016x}")
    assert datos["name"] == "estadisticas.prueba" and datos["message"] == "resumen-informe hogar=1"


def test_texto_fuera_de_una_traza():
    assert escribir(FormatoTexto()).endswith("INFO estadisticas.prueba [-] resumen-informe hogar=1")


def test_los_nombres_de_las_metricas_red_son_los_de_django(nuevas):
    red.registrar(red.CLIENTE, red.KAFKA, "publish", 0.01, destino="estadisticas.aparcados")
    red.registrar(red.SERVIDOR, red.REST_OBO, "/x", 0.01, error="403")
    assert list(nuevas("gastos.camino.cliente.duracion")) == [
        (("gastos.camino", "kafka"), ("gastos.destino", "estadisticas.aparcados"), ("gastos.operacion", "publish"),
         ("resultado", "ok"))
    ]  # fmt: skip
    assert list(nuevas()) == [
        (("error.type", "403"), ("gastos.camino", "rest-obo"), ("gastos.operacion", "/x"), ("resultado", "error"))
    ]
    assert (red.REST_M2M, red.REST_OBO, red.KAFKA) == ("rest-m2m", "rest-obo", "kafka")
