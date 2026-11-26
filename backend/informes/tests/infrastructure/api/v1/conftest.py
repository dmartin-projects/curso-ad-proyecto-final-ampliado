"""Lo que comparten los tests de la API de informes (módulo 123): estadísticas detrás de un transporte de httpx."""

import functools

import httpx
import pytest

from informes.infrastructure import container

RESUMEN = {
    "hogar_id": 1,
    "mes": "2026-10",
    "ultimo_evento": None,
    "tendencia": [
        {"mes": m, "gastos": "10.00", "ingresos": "0", "ahorro": "-10.00"}
        for m in ("2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10")
    ],
    "dia_de_mas_gasto": {"dia": 5, "gasto_medio": "18.00"},
}


@pytest.fixture
def estadisticas(settings, monkeypatch, gastos_backend):
    """Estadísticas detrás de un transporte de httpx: apunta lo que recibe y contesta lo que diga el test."""
    settings.INFORMES_ESTADISTICAS_URL = "https://estadisticas-interno:8443"
    servicio = type("Estadisticas", (), {"autorizaciones": [], "estado": 200})()

    def contestar(peticion: httpx.Request) -> httpx.Response:
        servicio.autorizaciones.append(peticion.headers["Authorization"].removeprefix("Bearer "))
        return httpx.Response(servicio.estado, json=RESUMEN if servicio.estado == 200 else {"detail": "no"})

    transporte = httpx.MockTransport(contestar)
    monkeypatch.setattr(
        container, "EstadisticasPorHttp", functools.partial(container.EstadisticasPorHttp, transporte=transporte)
    )
    return servicio
