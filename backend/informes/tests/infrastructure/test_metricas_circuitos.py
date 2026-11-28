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


def test_semiabierto_sin_trafico_sigue_sin_cerrar_hasta_que_una_prueba_sale_bien(settings):
    """Pasado el enfriamiento (la clave «abierto» caduca), el circuito queda semiabierto hasta que alguien llama: sin
    tráfico, indefinidamente. Para la alerta de «más de 5 minutos» eso sigue siendo un destino sin llamada buena."""
    settings.INFORMES_ESTADISTICAS_URL = ""
    circuito = container.circuito_del_maquetador(settings.MAQUETADOR_GRPC_DESTINO)
    circuito.abrir(60)
    cache.delete(circuito.clave_abierto)  # lo que hace el TTL al acabar el enfriamiento

    assert [o.value for o in metricas_circuitos.observar(None)] == [1]
    circuito.llamar(lambda: "la prueba sale bien")
    assert [o.value for o in metricas_circuitos.observar(None)] == [0]
