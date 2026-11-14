"""La documentación y el esquema OpenAPI: públicos en desarrollo, no en producción (PUBLICAR_DOCS=false)."""

import pytest
from fastapi.testclient import TestClient

from estadisticas.ajustes import ajustes
from estadisticas.infrastructure.api.app import crear_app


@pytest.fixture
def app_con(monkeypatch):
    def montar(publicar: str):
        monkeypatch.setenv("PUBLICAR_DOCS", publicar)
        ajustes.cache_clear()
        return TestClient(crear_app())

    yield montar
    ajustes.cache_clear()  # los demás tests, con los ajustes de siempre


@pytest.mark.parametrize("publicar, esperado", [("true", 200), ("false", 404)])
def test_docs_y_openapi_solo_si_se_publican(app_con, publicar, esperado):
    cliente = app_con(publicar)
    assert cliente.get("/estadisticas/docs").status_code == esperado
    assert cliente.get("/estadisticas/openapi.json").status_code == esperado
    assert cliente.get("/redoc").status_code == 404  # ReDoc, nunca: no está detrás del prefijo de Caddy
