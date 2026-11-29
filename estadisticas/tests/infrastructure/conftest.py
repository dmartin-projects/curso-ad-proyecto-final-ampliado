"""Tests de infraestructura: PostgreSQL de verdad (la proyección usa INSERT … ON CONFLICT) y, los de Kafka, Kafka.

Dónde están: POSTGRES_TESTS (usuario:clave@host:puerto, por defecto el del compose de desarrollo) y
KAFKA_BOOTSTRAP_SERVERS (la variable del propio servicio, por defecto localhost:9092).
"""

import io
import json
import os
import time
import uuid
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
# Módulo 119: el authorization server de Django (otra clave, otro JWKS, otro emisor) y sus tokens de servicio
DEL_SERVIDOR, PUBLICA_DEL_SERVIDOR = _par_de_claves()
EMISOR_OAUTH = "http://django.test/api/oauth"
os.environ["OAUTH_JWKS_URL"] = f"{EMISOR_OAUTH}/.well-known/jwks.json"
os.environ["OAUTH_EMISOR"] = EMISOR_OAUTH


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
    estado.del_servidor = [jwk(PUBLICA_DEL_SERVIDOR, "oidc-1")]  # módulo 119: /api/oauth/.well-known/jwks.json
    estado.publicar = lambda publica, kid: estado.keys.append(jwk(publica, kid))

    class Abridor:
        """Lo que PyJWKClient usa para la petición HTTP (urllib): se sustituye solo eso, así su fetch_data (y lo que
        anota de cada descarga) es el de verdad."""

        def open(self, peticion, timeout):
            estado.pedidas.append(1)
            if estado.caido:
                raise URLError("Django no contesta")
            claves = estado.del_servidor if "/api/oauth/" in peticion.full_url else estado.keys
            return io.BytesIO(json.dumps({"keys": list(claves)}).encode())

    monkeypatch.setattr("jwt.jwks_client.urllib.request.build_opener", lambda *handlers: Abridor())
    container.claves_jwt.cache_clear()  # una caché del JWKS nueva en cada test
    container.claves_del_servidor_oauth.cache_clear()
    yield estado
    container.claves_jwt.cache_clear()
    container.claves_del_servidor_oauth.cache_clear()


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

    from estadisticas.infrastructure.database.sql.sqlalchemy_setup import motor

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


@pytest.fixture
def token_de_servicio():
    """token_de_servicio() → un JWT de client credentials como los del 119 (RFC 9068: typ at+jwt, aud, scope…)."""

    def _token(
        *, scope="estadisticas:informes", typ="at+jwt", alg="RS256", clave=None, kid="oidc-1", vida=300, **cambios
    ):
        ahora = int(time.time())
        datos = {"iss": EMISOR_OAUTH, "sub": "gastos-backend", "client_id": "gastos-backend", "scope": scope}
        datos |= {
            "aud": "https://estadisticas.gastos.internal",
            "iat": ahora,
            "exp": ahora + vida,
            "jti": "j-1",
        } | cambios
        datos = {k: v for k, v in datos.items() if v is not None}
        firma = None if alg == "none" else (clave or DEL_SERVIDOR)
        return jwt.encode(datos, firma, algorithm=alg, headers={"kid": kid, "typ": typ})

    return _token


# ── Módulo 121: Kafka de verdad, con SASL_SSL y las ACLs de estadísticas (tests/infrastructure/broker_kafka.py) ──
@pytest.fixture
def topics(monkeypatch):
    """Topics, grupo y usuario de usar y tirar: un test NUNCA escribe en los topics de desarrollo (ver el módulo 85)
    y el servicio se conecta con los permisos que tendrá en producción (módulo 121)."""
    from confluent_kafka.admin import AdminClient, NewTopic
    from pydantic import SecretStr

    from estadisticas.ajustes import ajustes
    from tests.infrastructure import broker_kafka

    broker_kafka.exigir_broker()
    admin = AdminClient(broker_kafka.config_admin())
    sufijo = uuid.uuid4().hex[:8]
    nombres = broker_kafka.script().Nombres(
        movimientos=f"test.movimientos.{sufijo}",
        membresias=f"test.membresias.{sufijo}",
        sesiones=f"test.sesiones.{sufijo}",
        aparcados=f"test.aparcados.{sufijo}",  # el consumidor no lo crea: solo comprueba que existe (como crear_topics)
        grupo=f"test-{sufijo}",
        grupo_reintentos=f"test-{sufijo}-reintentos",
    )
    nuevos = [NewTopic(nombres.movimientos, 3, 1), NewTopic(nombres.membresias, 1, 1)]
    nuevos += [NewTopic(nombres.sesiones, 1, 1), NewTopic(nombres.aparcados, 1, 1)]
    for f in admin.create_topics(nuevos).values():
        f.result()
    usuario, contrasena = broker_kafka.usuario_temporal(admin, "estadisticas", nombres)
    a = ajustes()
    monkeypatch.setattr(a, "topic_movimientos", nombres.movimientos)
    monkeypatch.setattr(a, "topic_membresias", nombres.membresias)
    monkeypatch.setattr(a, "topic_sesiones", nombres.sesiones)  # módulo 92: tampoco se lee el de desarrollo
    monkeypatch.setattr(a, "kafka_grupo", nombres.grupo)
    monkeypatch.setattr(a, "topic_dlq", nombres.aparcados)
    monkeypatch.setattr(a, "kafka_usuario", usuario)
    monkeypatch.setattr(a, "kafka_contrasena", SecretStr(contrasena))
    monkeypatch.setattr(a, "kafka_ca", broker_kafka.ca())
    yield nombres.movimientos
    broker_kafka.borrar_usuario(admin, usuario)
    for f in admin.delete_topics([t.topic for t in nuevos]).values():
        f.result()


@pytest.fixture
async def motor_asincrono(anyio_backend):
    """El motor de los use cases, iniciado en el event loop del test, como lo inicia el lifespan de la API."""
    from estadisticas.infrastructure.database.sql import sqlalchemy_setup

    sqlalchemy_setup.iniciar()
    yield
    await sqlalchemy_setup.cerrar()
