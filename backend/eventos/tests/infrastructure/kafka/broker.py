"""Kafka de verdad en los tests (módulo 121): el broker de desarrollo (compose.eventos.yaml; en el CI, el mismo), con
SASL_SSL, SCRAM y ACLs, como en producción.

Los tests solo conocen la contraseña del administrador (infra/local/kafka/admin.env, que lee config/settings/test.py).
Con ella, cada test crea lo suyo y lo borra al terminar: topics de usar y tirar (`test.*`) y usuarios SCRAM de usar y
tirar con los permisos de un ROL del catálogo (infra/kafka/aprovisionar.py) sobre esos topics. Así se prueban las
ACLs de verdad sin tocar los usuarios ni los topics de desarrollo.

Sin broker, los tests de Kafka se saltan; con KAFKA_EXIGIR=1 (el CI), fallan: en el CI saltarse un test de seguridad
no puede pasar desapercibido.
"""

import importlib.util
import os
import secrets
import sys
import uuid
from functools import cache
from pathlib import Path

import pytest
from django.conf import settings

RAIZ = Path(__file__).resolve().parents[5]


@cache
def script():
    """infra/kafka/aprovisionar.py como módulo (el catálogo, config, planificar, ejecutar…)."""
    ruta = RAIZ / "infra" / "kafka" / "aprovisionar.py"
    spec = importlib.util.spec_from_file_location("infra_kafka_aprovisionar", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses lo busca ahí
    spec.loader.exec_module(modulo)
    return modulo


def config_admin() -> dict:
    return script().config(
        settings.KAFKA_BOOTSTRAP_SERVERS,
        settings.KAFKA_ADMIN_USUARIO,
        settings.KAFKA_ADMIN_CONTRASENA,
        settings.KAFKA_CA,
    )


@cache
def motivo_para_no_probar() -> str | None:
    """None si hay broker y el admin entra; si no, por qué (para el skip, o para el fallo con KAFKA_EXIGIR=1)."""
    if not settings.KAFKA_ADMIN_CONTRASENA:
        return "sin credenciales de Kafka (uv run infra/kafka/aprovisionar.py desarrollo)"
    try:
        base = config_admin()
    except SystemExit as e:  # la CA no existe
        return str(e)
    if not script().puede_conectar(base, base["sasl.username"], base["sasl.password"]):
        return f"sin Kafka con SASL_SSL en {settings.KAFKA_BOOTSTRAP_SERVERS} (compose.eventos.yaml)"
    return None


def exigir_broker() -> None:
    if motivo := motivo_para_no_probar():
        if os.environ.get("KAFKA_EXIGIR") == "1":
            pytest.fail(f"KAFKA_EXIGIR=1 y {motivo}")
        pytest.skip(motivo)


def nombres_de_prueba():
    """Los recursos del catálogo con nombres de usar y tirar."""
    sufijo = uuid.uuid4().hex[:8]
    return script().Nombres(
        movimientos=f"test.movimientos.{sufijo}",
        membresias=f"test.membresias.{sufijo}",
        sesiones=f"test.sesiones.{sufijo}",
        aparcados=f"test.aparcados.{sufijo}",
        grupo=f"test-estadisticas-{sufijo}",
        grupo_reintentos=f"test-estadisticas-{sufijo}-reintentos",
    )


def usuario_temporal(admin, rol: str, nombres) -> tuple[str, str]:
    """Un usuario SCRAM nuevo con los permisos de `rol` sobre `nombres` (y nada más). Devuelve (usuario, contraseña)."""
    a = script()
    usuario, contrasena = f"test-{rol}-{uuid.uuid4().hex[:8]}", secrets.token_urlsafe(24)
    base = config_admin()
    plan = a.planificar(admin, base, {usuario: contrasena}, nombres=nombres, roles={usuario: rol})
    a.ejecutar(admin, plan)
    a.esperar_credencial(base, usuario, contrasena)
    return usuario, contrasena


def borrar_usuario(admin, usuario: str) -> None:
    """El usuario y sus ACLs (un plan sin permisos: todas sobran), si aún existe."""
    a = script()
    existe = usuario in a.usuarios_scram(admin)
    plan = a.Plan(acls_sobrantes=a.acls_de(admin, usuario), usuarios_sobrantes=[usuario] if existe else [])
    a.ejecutar(admin, plan)
