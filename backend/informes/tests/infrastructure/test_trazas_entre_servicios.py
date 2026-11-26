"""La traza y el RED de los caminos síncronos de Django (módulo 124), con OpenTelemetry en memoria (la fixture
`telemetria`) y el otro lado de verdad en un puerto libre: un servidor gRPC con mTLS (el del maquetador) y un HTTPS con
mTLS (el interno de estadísticas). Lo que se comprueba es lo que cruza la red: el `traceparent` que recibe el otro
servicio es el del span de cliente de Django, hijo del span que estaba en curso (la petición de la vista previa o la
tarea del informe). Lo que hace el otro lado con él (continuar la traza) lo prueban sus tests."""

import grpc
import pytest
from django.core.cache import cache
from opentelemetry import trace

from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio
from core.infrastructure.telemetry import red
from core.tests import pki
from core.tests.fakes.tokens_de_servicio_fake import TokensDeServicioFake
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure.estadisticas.estadisticas_por_http import (
    SCOPES_DE_SERVICIO,
    EstadisticasPorHttp,
    Transitorio,
)
from informes.tests.infrastructure.estadisticas.test_estadisticas_por_https import interno  # noqa: F401 — fixture
from informes.tests.infrastructure.grpc.test_maquetador_grpc import adapter as adapter_grpc
from informes.tests.infrastructure.grpc.test_maquetador_grpc import datos, servidor  # noqa: F401 — fixture

tracer = trace.get_tracer("pruebas")
CLIENTE = "gastos.camino.cliente.duracion"


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()  # el estado de los circuitos


def partes(traceparent: str) -> tuple[str, str]:
    """00-<trace_id>-<span_id del padre>-<flags> → (trace_id, span_id)."""
    version, traza, padre, _flags = traceparent.split("-")
    assert version == "00"
    return traza, padre


def de_la_traza(telemetria, traza: str):
    return [s for s in telemetria.spans() if f"{s.context.trace_id:032x}" == traza]


@pytest.fixture
def medidas(telemetria):
    """Las medidas de un camino desde que empezó el test: {atributos: cuántas}. El lector de métricas es acumulativo
    (lleva las de toda la sesión), así que se resta lo que había."""
    antes = {k: v[0] for k, v in telemetria.metrica(CLIENTE).items()}

    def _medidas(camino: str) -> dict:
        ahora = {k: v[0] - antes.get(k, 0) for k, v in telemetria.metrica(CLIENTE).items()}
        return {k: n for k, n in ahora.items() if n and ("gastos.camino", camino) in k}

    return _medidas


# ── gRPC: Django → maquetador ──
def test_grpc_el_traceparent_viaja_en_la_metadata_y_cuelga_de_la_peticion(telemetria, servidor):  # noqa: F811
    servicer, destino = servidor
    with tracer.start_as_current_span("GET vista-previa") as peticion:
        adapter_grpc(destino).pdf(datos())

    traza, padre = partes(servicer.metadatos[0]["traceparent"])
    assert traza == f"{peticion.get_span_context().trace_id:032x}"  # la misma traza que la petición
    [cliente] = [s for s in de_la_traza(telemetria, traza) if s.kind is trace.SpanKind.CLIENT]
    assert f"{cliente.context.span_id:016x}" == padre  # el maquetador cuelga del span de cliente de gRPC…
    assert cliente.parent.span_id == peticion.get_span_context().span_id  # …que cuelga de la petición
    assert cliente.attributes["rpc.method"] == "MaquetarInforme"
    assert "authorization" not in str(cliente.attributes).lower()  # el token, nunca en la traza


def test_grpc_red_con_el_codigo_de_la_llamada(medidas, servidor):  # noqa: F811
    servicer, destino = servidor
    adapter_grpc(destino).pdf(datos())
    servicer.fallos = [grpc.StatusCode.RESOURCE_EXHAUSTED]  # load shedding: no se reintenta
    with pytest.raises(MaquetadorNoDisponibleException):
        adapter_grpc(destino).pdf(datos())

    base = (("gastos.camino", "grpc"), ("gastos.destino", "maquetador"), ("gastos.operacion", "MaquetarInforme"))
    assert medidas("grpc") == {
        (*base, ("resultado", "ok")): 1,
        (("error.type", "RESOURCE_EXHAUSTED"), *base, ("resultado", "error")): 1,
    }


def test_grpc_con_el_circuito_abierto_el_error_es_el_circuito(medidas, servidor):  # noqa: F811
    servicer, destino = servidor
    servicer.fallos = [grpc.StatusCode.DEADLINE_EXCEEDED]
    a = adapter_grpc(destino, umbral=1)
    for _ in range(2):
        with pytest.raises(MaquetadorNoDisponibleException):
            a.pdf(datos())
    errores = {dict(k)["error.type"] for k in medidas("grpc") if ("resultado", "error") in k}
    assert errores == {"DEADLINE_EXCEEDED", "circuito_abierto"}
    assert len(servicer.peticiones) == 1  # la segunda ni salió


# ── REST: Django → estadísticas (interno, mTLS) ──
def adapter_http(url: str, camino: str = red.REST_M2M) -> EstadisticasPorHttp:
    return EstadisticasPorHttp(
        url,
        auth=AuthDeServicio(TokensDeServicioFake(), "https://estadisticas.gastos.internal", SCOPES_DE_SERVICIO),
        camino=camino,
        circuito=CircuitBreaker(f"estadisticas:{url}", umbral=5, enfriamiento=30, cuentan=(Transitorio,)),
        tls=TlsDeServicio(pki.directorio() / "backend"),
        dormir=lambda s: None,
    )


@pytest.mark.parametrize("camino", [red.REST_M2M, red.REST_OBO])
def test_rest_el_traceparent_viaja_en_la_cabecera_con_el_camino(telemetria, medidas, interno, camino):  # noqa: F811
    https = interno()
    with tracer.start_as_current_span("informe del día 1") as tarea:
        adapter_http(https.url, camino).del_mes(7, Mes(2026, 10))

    traza, padre = partes(https.cabeceras[0]["traceparent"])
    assert traza == f"{tarea.get_span_context().trace_id:032x}"
    spans = {s.name: s for s in de_la_traza(telemetria, traza)}
    agrupa = spans["estadisticas resumen-informe"]
    assert agrupa.attributes["gastos.camino"] == camino and agrupa.parent.span_id == tarea.get_span_context().span_id
    [http] = [s for s in spans.values() if s.kind is trace.SpanKind.CLIENT]
    assert f"{http.context.span_id:016x}" == padre and http.parent.span_id == agrupa.context.span_id
    assert "authorization" not in {k.lower() for k in http.attributes}
    [(clave, n)] = medidas(camino).items()
    assert n == 1 and ("resultado", "ok") in clave and ("gastos.destino", "estadisticas") in clave


def test_rest_red_con_el_estado_http(medidas):
    import httpx

    def contesta(peticion: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"detail": "no"})

    a = EstadisticasPorHttp(
        "https://estadisticas.test",
        auth=AuthDeServicio(TokensDeServicioFake(), "https://estadisticas.gastos.internal", SCOPES_DE_SERVICIO),
        circuito=CircuitBreaker("estadisticas:prueba-403", umbral=5, enfriamiento=30, cuentan=(Transitorio,)),
        transporte=httpx.MockTransport(contesta),
    )
    with pytest.raises(EstadisticasNoDisponiblesException):
        a.del_mes(7, Mes(2026, 10))
    [clave] = medidas(red.REST_M2M)
    assert ("error.type", "403") in clave and ("resultado", "error") in clave
