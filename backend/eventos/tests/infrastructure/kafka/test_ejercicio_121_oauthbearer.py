"""Ejercicio 1 del 121: el relay ante Kafka con SASL/OAUTHBEARER y la identidad del 119 (gastos-backend).

Un broker propio para estos tests (apache/kafka:4.3.2 en Docker, con broker.env + oauth.env: el listener OAUTH) y el
JWKS del authorization server de Django servido en la misma red de Docker (un contenedor que solo sirve ese archivo).
El token lo emite el authorization server de verdad (client credentials con private_key_jwt, por el cliente del 119)
y lo valida el broker: firma, emisor, audiencia, caducidad.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
import time
import uuid

import jwt
import pytest
from confluent_kafka import KafkaError, Producer
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from eventos.tests.infrastructure.kafka import broker

KAFKA = broker.RAIZ / "infra" / "kafka"
CERTIFICADO = broker.RAIZ / "infra" / "local" / "ca" / "kafka"
AUDIENCIA = "https://kafka.gastos.internal"
TOPIC = "oauth.pruebas"


def _docker(*args, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def broker_oauth(tmp_path_factory, django_db_setup, django_db_blocker):
    """(bootstrap, nombre del contenedor) de un broker con el listener OAUTH, que confía en el JWKS de este Django."""
    from django.conf import settings
    from django.test import Client

    if not shutil.which("docker") or not (CERTIFICADO / "tls.crt").is_file():
        motivo = "sin Docker o sin el certificado de desarrollo de Kafka (uv run infra/ca/crear.py desarrollo)"
        pytest.fail(motivo) if os.environ.get("KAFKA_EXIGIR") == "1" else pytest.skip(motivo)
    jwks = tmp_path_factory.mktemp("jwks")
    with django_db_blocker.unblock():
        (jwks / "jwks.json").write_bytes(Client().get("/api/oauth/.well-known/jwks.json").content)
    os.chmod(jwks, 0o755)
    os.chmod(jwks / "jwks.json", 0o644)
    sufijo = uuid.uuid4().hex[:6]
    red, servidor, nombre = f"oauth-{sufijo}", f"jwks-{sufijo}", f"kafka-oauth-{sufijo}"
    puerto = _puerto_libre()
    url = "http://jwks:8000/jwks.json"
    _docker("network", "create", red)
    try:
        _docker("run", "-d", "--name", servidor, "--network", red, "--network-alias", "jwks", "-v", f"{jwks}:/jwks:ro",
                "python:3.13-slim", "python", "-m", "http.server", "8000", "-d", "/jwks")  # fmt: skip
        entorno = {
            "ADMIN_CONTRASENA": secrets.token_urlsafe(24),
            "KAFKA_LISTENERS": "OAUTH://:9095,BROKER://127.0.0.1:9094,CONTROLLER://127.0.0.1:9093",
            "KAFKA_ADVERTISED_LISTENERS": f"OAUTH://localhost:{puerto},BROKER://kafka:9094",
            "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP": "OAUTH:SASL_SSL,BROKER:SSL,CONTROLLER:SSL",
            "KAFKA_SASL_OAUTHBEARER_EXPECTED_ISSUER": settings.CLIENTE_DE_SERVICIO["emisor"],
            "KAFKA_SASL_OAUTHBEARER_JWKS_ENDPOINT_URL": url,
            "KAFKA_OPTS": f"-Dorg.apache.kafka.sasl.oauthbearer.allowed.urls={url}",
            "KAFKA_HEAP_OPTS": "-Xmx384m",
        }
        _docker(
            "run", "-d", "--name", nombre, "--network", red, "--add-host", "kafka:127.0.0.1",
            "-p", f"127.0.0.1:{puerto}:9095", "--env-file", str(KAFKA / "broker.env"), "--env-file", str(KAFKA / "oauth.env"),
            *[x for k, v in entorno.items() for x in ("-e", f"{k}={v}")],
            "-v", f"{KAFKA / 'arrancar.sh'}:/opt/gastos/arrancar.sh:ro", "-v", f"{CERTIFICADO}:/run/tls:ro",
            "--entrypoint", "/opt/gastos/arrancar.sh", "apache/kafka:4.3.2",
        )  # fmt: skip
        operador = ["--bootstrap-server", "kafka:9094", "--command-config", "/opt/kafka/config/tls/operador.properties"]
        fin = time.monotonic() + 90
        while _docker("exec", nombre, "/opt/kafka/bin/kafka-topics.sh", *operador, "--list", check=False).returncode:
            if time.monotonic() > fin:
                pytest.fail(_docker("logs", nombre, check=False).stdout[-3000:])
            time.sleep(1)
        _docker("exec", nombre, "/opt/kafka/bin/kafka-topics.sh", *operador, "--create", "--topic", TOPIC)
        # Las ACLs de gastos-backend (el `sub` del token), las del rol relay del catálogo, sobre este topic
        a = broker.script()
        for p in a.permisos("gastos-backend", a.Nombres(movimientos=TOPIC)):
            if p.nombre == TOPIC:
                for op in p.operaciones:
                    _docker("exec", nombre, "/opt/kafka/bin/kafka-acls.sh", *operador, "--add",
                            "--allow-principal", "User:gastos-backend", "--operation", op.title(), "--topic", TOPIC)  # fmt: skip
        yield f"localhost:{puerto}", nombre
    finally:
        for contenedor in (nombre, servidor):
            _docker("rm", "-f", contenedor, check=False)
        _docker("network", "rm", red, check=False)


@pytest.fixture
def gastos_backend_con_kafka(db, monkeypatch, settings, broker_oauth):
    """gastos-backend registrado como en producción, más la audiencia de Kafka, y el relay en OAUTHBEARER."""
    import httpx
    from django.conf import settings as ajustes
    from django.test import Client

    from core.infrastructure.identidad import fabrica
    from core.infrastructure.identidad.claves_de_servicio import jwk_publica
    from oauth.domain.enums.tipo_cliente import TipoCliente
    from oauth.tests.infrastructure.flujo import registrar
    from oauth.tests.infrastructure.servicio import MAQUETADOR

    registrar(
        "gastos-backend",
        tipo=TipoCliente.SERVICIO,
        scopes="maquetador:maquetar kafka:producir",
        redirect_uris=(),
        audiencias={MAQUETADOR: frozenset({"maquetador:maquetar"}), AUDIENCIA: frozenset({"kafka:producir"})},
        jwks={"keys": [jwk_publica(ajustes.CLIENTE_DE_SERVICIO["clave"])]},
    )

    def a_django(peticion: httpx.Request) -> httpx.Response:
        tipo = peticion.headers.get("content-type", "")
        r = Client().generic(peticion.method, peticion.url.raw_path.decode(), peticion.content, content_type=tipo)
        return httpx.Response(r.status_code, headers=dict(r.items()), content=r.content)

    monkeypatch.setattr(fabrica, "TRANSPORTE", httpx.MockTransport(a_django))
    settings.KAFKA_SASL_MECANISMO, settings.KAFKA_BOOTSTRAP_SERVERS = "OAUTHBEARER", broker_oauth[0]
    settings.KAFKA_CA = str(CERTIFICADO / "ca.crt")
    # confluent-kafka llama a oauth_cb al crear el cliente desde OTRO hilo: allí el token endpoint de los tests (el
    # Client de Django sobre la transacción del test) no ve a gastos-backend. El primer token se pide aquí, en este
    # hilo; oauth_cb lo encuentra en la caché del cliente del 119 (en el relay de verdad, el token endpoint es HTTP)
    from eventos.infrastructure.messaging import kafka

    kafka.token_para_kafka(AUDIENCIA)
    return fabrica.tokens_de_servicio()


def _entregar(productor: Producer) -> tuple[list, list]:
    errores, entregas = [], []
    productor.produce(TOPIC, value=b"hola", on_delivery=lambda e, _m: entregas.append(e))
    productor.flush(15)
    productor.poll(0.5)
    return entregas, errores


def _productor(config: dict, errores: list) -> Producer:
    return Producer({**config, "log_level": 0, "error_cb": errores.append, "delivery.timeout.ms": 10_000})


def test_el_relay_publica_con_el_token_de_gastos_backend(gastos_backend_con_kafka):
    from eventos.infrastructure.messaging import kafka

    token, caduca = kafka.token_para_kafka(AUDIENCIA)
    claims = jwt.decode(token, options={"verify_signature": False})
    assert (claims["sub"], claims["aud"], claims["scope"]) == ("gastos-backend", AUDIENCIA, "kafka:producir")
    assert caduca == claims["exp"]

    errores: list = []
    p = _productor(kafka._conexion_del_relay(), errores)  # la configuración de productor(), con nuestro error_cb
    entregas, _ = _entregar(p)
    assert len(entregas) == 1 and entregas[0] is None, (entregas, errores)


@pytest.mark.parametrize("caso", ["otra audiencia", "otra firma", "caducado"])
def test_el_broker_rechaza_un_token_que_no_vale(gastos_backend_con_kafka, settings, caso):
    from eventos.infrastructure.messaging import kafka

    bueno, _ = kafka.token_para_kafka(AUDIENCIA)
    claims = jwt.decode(bueno, options={"verify_signature": False})
    cabecera = jwt.get_unverified_header(bueno)
    if caso == "otra audiencia":  # un token de gastos-backend para el maquetador: firmado de verdad, otro `aud`
        from oauth.tests.infrastructure.servicio import MAQUETADOR

        token = gastos_backend_con_kafka.token(MAQUETADOR, frozenset({"maquetador:maquetar"}))
    else:
        otra = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        clave = otra.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        if caso == "caducado":  # con la clave buena del servidor (la de los tests), pero de hace una hora
            clave = settings.OAUTH2_PROVIDER["OIDC_RSA_PRIVATE_KEY"]
            publica = serialization.load_pem_private_key(clave.encode(), None).public_key()
            jwt.decode(
                bueno, publica, algorithms=["RS256"], audience=AUDIENCIA
            )  # es la clave que firma: solo cambia exp
            claims |= {"iat": claims["iat"] - 3600, "exp": claims["exp"] - 3600}
        token = jwt.encode(claims, clave, algorithm="RS256", headers=cabecera)
    config = {**kafka.config_oauth(AUDIENCIA), "oauth_cb": lambda _c: (token, time.time() + 300)}
    errores: list = []
    entregas, _ = _entregar(_productor(config, errores))
    assert not (entregas and entregas[0] is None)
    assert KafkaError._AUTHENTICATION in {e.code() for e in errores}, [e.str() for e in errores]


def test_con_un_token_bueno_y_sin_acl_no_escribe(gastos_backend_con_kafka, broker_oauth):
    from eventos.infrastructure.messaging import kafka

    otro = f"oauth.sin-acl.{uuid.uuid4().hex[:6]}"
    operador = ["--bootstrap-server", "kafka:9094", "--command-config", "/opt/kafka/config/tls/operador.properties"]
    _docker("exec", broker_oauth[1], "/opt/kafka/bin/kafka-topics.sh", *operador, "--create", "--topic", otro)
    errores, entregas = [], []
    p = _productor(kafka._conexion_del_relay(), errores)
    p.produce(otro, value=b"x", on_delivery=lambda e, _m: entregas.append(e))
    p.flush(15)
    assert entregas and entregas[0] is not None and entregas[0].code() == KafkaError.TOPIC_AUTHORIZATION_FAILED


def test_el_catalogo_da_a_gastos_backend_lo_del_relay_solo_con_oauth():
    a = broker.script()
    assert a.permisos("gastos-backend") == a.permisos("gastos-relay")
    assert "gastos-backend" not in a.USUARIOS  # sin usuario SCRAM: entra con su token
    assert json.dumps(a.OAUTH) == '{"gastos-backend": "relay"}'


def test_un_mecanismo_desconocido_no_arranca(settings):
    from django.core.exceptions import ImproperlyConfigured

    from eventos.infrastructure.messaging import kafka

    settings.KAFKA_SASL_MECANISMO = "PLAIN"
    with pytest.raises(ImproperlyConfigured, match="SCRAM-SHA-512 u OAUTHBEARER"):
        kafka.productor()
