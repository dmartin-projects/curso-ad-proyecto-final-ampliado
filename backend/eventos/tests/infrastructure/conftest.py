"""Los fixtures de Kafka de verdad (módulo 121): ver eventos/tests/infrastructure/kafka/broker.py."""

import pytest

from eventos.tests.infrastructure.kafka import broker


@pytest.fixture
def kafka():
    """El broker de desarrollo, como admin: {"admin": AdminClient, "base": config del admin}. Sin broker, skip."""
    from confluent_kafka.admin import AdminClient

    broker.exigir_broker()
    base = broker.config_admin()
    return {"admin": AdminClient(base), "base": base}


@pytest.fixture
def nombres(kafka):
    """Los topics del catálogo con nombres de usar y tirar (y sus particiones de producción); se borran al terminar."""
    from confluent_kafka.admin import NewTopic

    n = broker.nombres_de_prueba()
    topics = {n.movimientos: 3, n.membresias: 1, n.sesiones: 1, n.aparcados: 1}
    for f in kafka["admin"].create_topics([NewTopic(t, p, 1) for t, p in topics.items()]).values():
        f.result()
    yield n
    for f in kafka["admin"].delete_topics(list(topics)).values():
        f.result()


@pytest.fixture
def usuario_kafka(kafka, nombres):
    """usuario_kafka("relay") → la config de un cliente con un usuario NUEVO que tiene los permisos de ese rol sobre
    los topics de `nombres` (y nada más). El usuario y sus ACLs se borran al terminar."""
    creados = []

    def crear(rol: str, **cambios) -> dict:
        usuario, contrasena = broker.usuario_temporal(kafka["admin"], rol, nombres)
        creados.append(usuario)
        return {**kafka["base"], "sasl.username": usuario, "sasl.password": contrasena, **cambios}

    yield crear
    for usuario in creados:
        broker.borrar_usuario(kafka["admin"], usuario)
