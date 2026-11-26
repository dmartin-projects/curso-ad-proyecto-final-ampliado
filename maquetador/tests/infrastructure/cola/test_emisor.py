"""Quién puede encargar (módulo 122): el user_id que validó RabbitMQ, sin broker."""

from types import SimpleNamespace

from tests.infrastructure.cola.conftest import Almacen, ajustes, consumidor


def _m(user_id, **cabeceras):
    return SimpleNamespace(user_id=user_id, headers=cabeceras)


def test_solo_los_emisores_permitidos_o_la_copia_de_un_reintento():
    almacen = Almacen()
    try:
        c = consumidor(ajustes("/servicios", almacen, rabbitmq_contrasena="x"))
    finally:
        almacen.servidor.shutdown()
    assert c.emisor(_m("gastos-comandos")) == "gastos-comandos"
    assert c.emisor(_m("gastos-celery")) is None  # autenticado, pero no puede encargar
    assert c.emisor(_m(None)) is None  # sin user_id: no se sabe de quién es
    assert c.emisor(_m("maquetador", **{"x-reintento": 1, "x-emisor": "gastos-comandos"})) == "gastos-comandos"
    assert c.emisor(_m("maquetador")) is None  # el propio maquetador, si no es un reintento, no se encarga nada
    assert c.emisor(_m("maquetador", **{"x-reintento": 1, "x-emisor": "gastos-celery"})) is None
