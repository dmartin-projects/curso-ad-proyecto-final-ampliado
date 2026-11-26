import pytest

from eventos.tests.infrastructure.rabbitmq import broker


@pytest.fixture
def vhost():
    broker.exigir_broker()
    v = broker.rmq.crear_vhost("/pruebas-django")
    yield v
    broker.rmq.borrar_vhost(v)
