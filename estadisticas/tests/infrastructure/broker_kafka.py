"""Kafka de verdad en los tests (módulo 121): el broker de desarrollo (compose.eventos.yaml; en el CI, el mismo), con
SASL_SSL, SCRAM y ACLs, como en producción.

Los tests solo conocen la contraseña del administrador: KAFKA_ADMIN_CONTRASENA o ../infra/local/kafka/admin.env (uv run
infra/kafka/aprovisionar.py desarrollo). Con ella, cada test crea sus topics de usar y tirar y un usuario SCRAM de usar
y tirar con los permisos del rol `estadisticas` del catálogo (infra/kafka/aprovisionar.py) sobre ellos, y el servicio
se conecta con ese usuario: lo que se prueba son las ACLs que se despliegan. Sin broker, se saltan; con
KAFKA_EXIGIR=1 (el CI), fallan. Lo mismo que eventos/tests/infrastructure/kafka/broker.py en Django.
"""

import importlib.util
import os
import secrets
import sys
import uuid
from functools import cache
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]


@cache
def script():
    """infra/kafka/aprovisionar.py como módulo (el catálogo, config, planificar, ejecutar…)."""
    ruta = RAIZ / "infra" / "kafka" / "aprovisionar.py"
    spec = importlib.util.spec_from_file_location("infra_kafka_aprovisionar", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses lo busca ahí
    spec.loader.exec_module(modulo)
    return modulo


def ca() -> Path:
    return Path(os.environ.get("KAFKA_CA") or RAIZ / "infra" / "local" / "ca" / "ca" / "ca.crt")


def bootstrap() -> str:
    return os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")


def _contrasena_admin() -> str:
    if valor := os.environ.get("KAFKA_ADMIN_CONTRASENA"):
        return valor
    archivo = RAIZ / "infra" / "local" / "kafka" / "admin.env"
    return script().leer_env(archivo).get("KAFKA_ADMIN_CONTRASENA", "") if archivo.is_file() else ""


@cache
def motivo_para_no_probar() -> str | None:
    if not _contrasena_admin():
        return "sin credenciales de Kafka (uv run infra/kafka/aprovisionar.py desarrollo)"
    if not ca().is_file():
        return f"sin la CA de desarrollo en {ca()} (uv run infra/ca/crear.py desarrollo)"
    base = config_admin()
    if not script().puede_conectar(base, base["sasl.username"], base["sasl.password"]):
        return f"sin Kafka con SASL_SSL en {bootstrap()} (compose.eventos.yaml)"
    return None


def exigir_broker() -> None:
    if motivo := motivo_para_no_probar():
        if os.environ.get("KAFKA_EXIGIR") == "1":
            pytest.fail(f"KAFKA_EXIGIR=1 y {motivo}")
        pytest.skip(motivo)


def config_admin() -> dict:
    return script().config(bootstrap(), script().ADMIN, _contrasena_admin(), ca())


def usuario_temporal(admin, rol: str, nombres) -> tuple[str, str]:
    """Un usuario SCRAM nuevo con los permisos de `rol` sobre `nombres` (y nada más). Devuelve (usuario, contraseña)."""
    a = script()
    usuario, contrasena = f"test-{rol}-{uuid.uuid4().hex[:8]}", secrets.token_urlsafe(24)
    plan = a.planificar(admin, config_admin(), {usuario: contrasena}, nombres=nombres, roles={usuario: rol})
    a.ejecutar(admin, plan)
    a.esperar_credencial(config_admin(), usuario, contrasena)
    return usuario, contrasena


def borrar_usuario(admin, usuario: str) -> None:
    a = script()
    existe = usuario in a.usuarios_scram(admin)
    a.ejecutar(admin, a.Plan(acls_sobrantes=a.acls_de(admin, usuario), usuarios_sobrantes=[usuario] if existe else []))
