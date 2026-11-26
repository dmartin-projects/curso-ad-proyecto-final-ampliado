import pytest

from eventos.tests.infrastructure.rabbitmq import broker


@pytest.fixture
def vhost():
    """Un vhost de usar y tirar con la topología de /servicios (infra/rabbitmq/pruebas.py)."""
    broker.exigir_broker()
    v = broker.rmq.crear_vhost("/pruebas-informes")
    yield v
    broker.rmq.borrar_vhost(v)
