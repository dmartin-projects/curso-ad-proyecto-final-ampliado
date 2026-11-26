"""RabbitMQ de verdad para los tests de Django (módulo 122): el de desarrollo (compose.yaml; en el CI, el mismo), con un
vhost de usar y tirar por test (infra/rabbitmq/pruebas.py) y los usuarios del catálogo con sus contraseñas de
desarrollo. Sin broker, los tests se saltan; con RABBITMQ_EXIGIR=1 (el CI), fallan."""

import importlib.util
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[5]
_spec = importlib.util.spec_from_file_location("pruebas_rabbitmq", RAIZ / "infra" / "rabbitmq" / "pruebas.py")
rmq = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rmq)


def exigir_broker() -> None:
    if (motivo := rmq.disponible()) is not None:
        no_disponible(motivo)


def no_disponible(motivo: str) -> None:
    """Lo que hace falta para el test no está: se salta, salvo con RABBITMQ_EXIGIR=1, que falla."""
    if rmq.exigido():
        pytest.fail(f"RABBITMQ_EXIGIR=1 y {motivo}")
    pytest.skip(motivo)


def conectar(usuario: str, vhost: str, *, contrasena: str | None = None):
    """La conexión de Django (core/infrastructure/rabbitmq/conexion.py) como `usuario`, ya abierta."""
    from core.infrastructure.rabbitmq.conexion import conexion

    c = conexion(usuario, rmq.contrasenas()[usuario] if contrasena is None else contrasena, vhost=vhost, timeout=5)
    c.connect()
    return c


def esperar(cola: str, vhost: str, *, usuario: str, segundos: float = 10):
    """El primer mensaje de `cola` (con ack), o None."""
    c = conectar(usuario, vhost)
    try:
        canal = c.channel()
        for _ in range(int(segundos * 10)):
            m = canal.basic_get(cola, no_ack=True)
            if m is not None:
                return m
            time.sleep(0.1)
        return None
    finally:
        c.release()


def contar(cola: str, vhost: str, *, usuario: str) -> int:
    c = conectar(usuario, vhost)
    try:
        return c.channel().queue_declare(cola, passive=True).message_count
    finally:
        c.release()
