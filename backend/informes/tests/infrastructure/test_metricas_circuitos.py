"""El estado de los circuit breakers como métrica (módulo 124): lee la misma clave de Redis que el container."""

import pytest
from django.core.cache import cache

from informes.infrastructure import container
from informes.infrastructure.metrics import metricas_circuitos


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()


def test_uno_por_destino_y_abierto_cuando_lo_abre_el_container(settings):
    settings.MAQUETADOR_GRPC_DESTINO = "maquetador:50051"
    settings.INFORMES_ESTADISTICAS_URL = "https://estadisticas-interno:8443"
    container.circuito_del_maquetador("maquetador:50051").abrir(60)

    medidas = {o.attributes["circuito"]: o.value for o in metricas_circuitos.observar(None)}

    assert medidas == {"maquetador": 1, "estadisticas": 0}


def test_sin_estadisticas_configurado_solo_el_maquetador(settings):
    settings.INFORMES_ESTADISTICAS_URL = ""
    assert [o.attributes for o in metricas_circuitos.observar(None)] == [{"circuito": "maquetador"}]
