"""Los logs del maquetador (módulo 124): en JSON con los nombres de Django (trace_id, span_id, trabajo_id) y sin dejar
el trace_id como atributo del registro (lo llevaría también el log de OTLP)."""

import io
import json
import logging

from opentelemetry import trace

from maquetador.infrastructure.telemetry import red
from maquetador.infrastructure.telemetry.registro import ConTrabajo, FormatoJson, FormatoTexto, con_trabajo


def escribir(formateador, mensaje="hola") -> tuple[str, logging.LogRecord]:
    salida, registros = io.StringIO(), []
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(formateador)
    manejador.addFilter(lambda r: registros.append(r) or True)
    registro = logging.getLogger("maquetador.prueba")
    registro.addHandler(manejador)
    registro.propagate = False
    try:
        registro.warning(mensaje)
    finally:
        registro.removeHandler(manejador)
    return salida.getvalue().strip(), registros[0]


def test_json_con_la_traza_y_el_trabajo(telemetria):
    with trace.get_tracer("pruebas").start_as_current_span("encargo") as span, con_trabajo("t-7"):
        linea, registro = escribir(FormatoJson(), "maquetado")
    datos = json.loads(linea)
    contexto = span.get_span_context()
    assert datos == {
        "asctime": datos["asctime"], "levelname": "WARNING", "name": "maquetador.prueba",
        "trace_id": f"{contexto.trace_id:032x}", "span_id": f"{contexto.span_id:016x}", "trabajo_id": "t-7",
        "message": "maquetado",
    }  # fmt: skip
    assert not hasattr(registro, "trace_id")


def test_texto_fuera_de_una_traza():
    linea, _ = escribir(FormatoTexto())
    assert linea.endswith("WARNING maquetador.prueba [-] [-] hola")


def test_el_filtro_de_otlp_solo_pone_el_trabajo():
    registro = logging.LogRecord("x", logging.INFO, "", 0, "m", (), None)
    with con_trabajo("t-9"):
        assert ConTrabajo().filter(registro)
    assert registro.trabajo_id == "t-9" and not hasattr(registro, "trace_id")


def test_los_nombres_de_las_metricas_red_son_los_de_django(telemetria):
    red.registrar(red.CLIENTE, red.AMQP, "x", 0.01, destino="d")
    red.registrar(red.SERVIDOR, red.GRPC, "x", 0.01)
    assert telemetria.metrica("gastos.camino.cliente.duracion") and telemetria.metrica(
        "gastos.camino.servidor.duracion"
    )
    assert (red.GRPC, red.AMQP) == ("grpc", "amqp")


def test_httpx_no_escribe_las_urls_prefirmadas(monkeypatch):
    """La subida del PDF va a una URL prefirmada: su firma es una credencial y httpx la escribiría entera en INFO."""
    from maquetador.infrastructure.telemetry.registro import configurar_logs

    monkeypatch.setattr(logging, "basicConfig", lambda **_: None)  # sin tocar los handlers de los tests
    monkeypatch.setattr(logging.getLogger("httpx"), "level", logging.NOTSET)
    configurar_logs("json")
    assert logging.getLogger("httpx").getEffectiveLevel() == logging.WARNING
