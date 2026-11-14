"""Tests de infraestructura: PostgreSQL de verdad (la proyección usa INSERT … ON CONFLICT) y, los de Kafka, Kafka.

Dónde están: POSTGRES_TESTS (usuario:clave@host:puerto, por defecto el del compose de desarrollo) y
KAFKA_BOOTSTRAP_SERVERS (la variable del propio servicio, por defecto localhost:9092).
"""

import io
import json
import os
import time
from types import SimpleNamespace
from urllib.error import URLError

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

# Antes de importar el servicio: su configuración se lee una vez (lru_cache)
BD_TEST = "estadisticas_test"
SERVIDOR = os.environ.get("POSTGRES_TESTS", "gastos:gastos@localhost:5432")
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{SERVIDOR}/{BD_TEST}"


def _par_de_claves() -> tuple[str, str]:
    """Un par RSA como el de Django: la privada firma (aquí, los tests); la pública es la que conoce el servicio."""
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    privada = clave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    publica = (
        clave.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return privada, publica


PRIVADA, PUBLICA = _par_de_claves()
OTRA_PRIVADA, _ = _par_de_claves()  # la de alguien que no es Django
os.environ["JWT_JWKS_URL"] = "http://django.test/api/v1/auth/jwks/"


@pytest.fixture
def clave_publica() -> str:
    return PUBLICA


@pytest.fixture
def par_de_claves():
    return _par_de_claves


@pytest.fixture(autouse=True)
def jwks(monkeypatch):
    """El JWKS de Django, sin Django: lo que respondería GET /api/v1/auth/jwks/. jwks.publicar() simula una rotación."""
    from jwt.algorithms import RSAAlgorithm

    from estadisticas.infrastructure import container

    def jwk(publica: str, kid: str) -> dict:
        clave = RSAAlgorithm.to_jwk(serialization.load_pem_public_key(publica.encode()), as_dict=True)
        return {**clave, "kid": kid, "alg": "RS256", "use": "sig"}

    estado = SimpleNamespace(keys=[jwk(PUBLICA, "clave-1")], pedidas=[], caido=False)
    estado.publicar = lambda publica, kid: estado.keys.append(jwk(publica, kid))

    class Abridor:
        """Lo que PyJWKClient usa para la petición HTTP (urllib): se sustituye solo eso, así su fetch_data (y lo que
        anota de cada descarga) es el de verdad."""

        def open(self, peticion, timeout):
            estado.pedidas.append(1)
            if estado.caido:
                raise URLError("Django no contesta")
            return io.BytesIO(json.dumps({"keys": list(estado.keys)}).encode())

    monkeypatch.setattr("jwt.jwks_client.urllib.request.build_opener", lambda *handlers: Abridor())
    container.claves_jwt.cache_clear()  # una caché del JWKS nueva en cada test
    yield estado
    container.claves_jwt.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def base_de_datos():
    """Crea la base de datos de los tests y le aplica las migraciones de Alembic (así también se prueban)."""
    with psycopg.connect(f"postgresql://{SERVIDOR}/postgres", autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {BD_TEST} WITH (FORCE)")
        c.execute(f"CREATE DATABASE {BD_TEST}")
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(os.path.join(os.path.dirname(__file__), "..", "..", "alembic.ini")), "head")
    yield


@pytest.fixture(autouse=True)
def tablas_vacias():
    from sqlalchemy import text

    from estadisticas.infrastructure.database.sesiones import motor

    with motor().begin() as c:
        c.execute(text("TRUNCATE movimientos, membresias, progreso, sesiones_cerradas, versiones_borradas"))
    yield


@pytest.fixture
def token():
    """token(usuario_id) → un access token como los de Django (simplejwt: user_id en texto; RS256 con kid)."""

    def _token(
        usuario_id: int,
        *,
        tipo="access",
        caduca_en=600,
        firma_ajena=False,
        aud=("gastos-api", "gastos-estadisticas"),
        iss="gastos",
        kid="clave-1",
        clave=None,
        sid=None,
    ):
        ahora = int(time.time())
        datos = {"token_type": tipo, "exp": ahora + caduca_en, "iat": ahora, "jti": "x", "user_id": str(usuario_id)}
        datos |= {"aud": list(aud), "iss": iss} | ({"sid": sid} if sid else {})  # módulo 92: la sesión
        privada = clave or (OTRA_PRIVADA if firma_ajena else PRIVADA)
        return jwt.encode(datos, privada, algorithm="RS256", headers={"kid": kid})

    return _token
