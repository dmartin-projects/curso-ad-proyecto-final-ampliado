"""Lo común a todos los tests: el event loop de los tests asíncronos y OpenTelemetry en memoria para los que lo miran
(módulos 89 y 124)."""

import pytest


@pytest.fixture
def anyio_backend():
    """Los tests marcados con pytest.mark.anyio, en asyncio (el event loop de uvicorn); sin esto, anyio los repetiría
    también con trio."""
    return "asyncio"


class Telemetria:
    """Lo que ha generado el código bajo prueba: spans y medidas de los histogramas."""

    def __init__(self, trazas, metricas):
        self._trazas, self._metricas = trazas, metricas

    def spans(self, nombre=None):
        return [s for s in self._trazas.get_finished_spans() if nombre is None or s.name == nombre]

    def metrica(self, nombre) -> dict:
        """{atributos (tupla ordenada): cuántas medidas} de un histograma; acumulativo en toda la sesión."""
        datos = self._metricas.get_metrics_data()
        valores = {}
        for rm in datos.resource_metrics if datos else []:
            for sm in rm.scope_metrics:
                for m in sm.metrics:
                    if m.name == nombre:
                        for p in m.data.data_points:
                            valores[tuple(sorted(p.attributes.items()))] = p.count
        return valores


@pytest.fixture(scope="session")
def _telemetria_sesion():
    # Los proveedores globales se fijan UNA vez por proceso: el primer test que los pide los configura para todos
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from estadisticas.infrastructure.telemetry import telemetria

    trazas, metricas = InMemorySpanExporter(), InMemoryMetricReader()
    assert telemetria.configurar("estadisticas-test", exportador=trazas, lector_metricas=metricas)
    return Telemetria(trazas, metricas)


@pytest.fixture
def telemetria(_telemetria_sesion):
    _telemetria_sesion._trazas.clear()
    return _telemetria_sesion


@pytest.fixture
def nuevas(telemetria):
    """Las medidas de un histograma desde que empezó el test (el lector es acumulativo)."""
    nombres = ("gastos.camino.servidor.duracion", "gastos.camino.cliente.duracion")
    antes = {n: telemetria.metrica(n) for n in nombres}

    def _nuevas(nombre="gastos.camino.servidor.duracion") -> dict:
        ahora = telemetria.metrica(nombre)
        return {k: n - antes[nombre].get(k, 0) for k, n in ahora.items() if n != antes[nombre].get(k)}

    return _nuevas
