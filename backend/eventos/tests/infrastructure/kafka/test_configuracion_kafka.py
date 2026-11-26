"""La configuración de Kafka del módulo 121, sin broker: los clientes, el catálogo de ACLs y las credenciales de
desarrollo."""

import logging
import re
import stat

import pytest
from confluent_kafka import KafkaError
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command

from core.tests import pki
from eventos.infrastructure.messaging import kafka
from eventos.tests.infrastructure.kafka import broker


@pytest.fixture
def credenciales(settings):
    ca = pki.directorio() / "backend" / "ca.crt"  # una CA de verdad (la de los tests): librdkafka la carga
    settings.KAFKA_USUARIO, settings.KAFKA_CONTRASENA = "gastos-relay", "secreta"
    settings.KAFKA_ADMIN_USUARIO, settings.KAFKA_ADMIN_CONTRASENA = "admin", "muy-secreta"
    settings.KAFKA_CA, settings.KAFKA_BOOTSTRAP_SERVERS = str(ca), "kafka:9092"
    return settings


# ── Los clientes ──
def test_el_relay_va_por_sasl_ssl_con_scram_y_su_usuario(credenciales):
    c = kafka.config_base(credenciales.KAFKA_USUARIO, credenciales.KAFKA_CONTRASENA)
    assert {k: v for k, v in c.items() if k != "error_cb"} == {
        "bootstrap.servers": "kafka:9092",
        "security.protocol": "SASL_SSL",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": "gastos-relay",
        "sasl.password": "secreta",
        "ssl.ca.location": credenciales.KAFKA_CA,
        "ssl.endpoint.identification.algorithm": "https",
    }


@pytest.mark.parametrize("falta", ["KAFKA_USUARIO", "KAFKA_CONTRASENA"])
def test_sin_credenciales_el_relay_no_arranca(credenciales, falta):
    setattr(credenciales, falta, "")
    with pytest.raises(ImproperlyConfigured, match="faltan KAFKA_USUARIO y KAFKA_CONTRASENA"):
        kafka.productor()


def test_sin_credenciales_publicar_eventos_no_arranca(credenciales):
    credenciales.KAFKA_CONTRASENA = ""
    with pytest.raises(ImproperlyConfigured):
        call_command("publicar_eventos", "--una-vez")


def test_crear_topics_es_el_admin_y_sin_su_contrasena_no_arranca(credenciales):
    assert kafka.admin() is not None
    credenciales.KAFKA_ADMIN_CONTRASENA = ""
    with pytest.raises(ImproperlyConfigured, match="KAFKA_ADMIN_USUARIO y KAFKA_ADMIN_CONTRASENA"):
        call_command("crear_topics")


def test_sin_la_ca_no_hay_cliente(credenciales, tmp_path):
    credenciales.KAFKA_CA = str(tmp_path / "no-existe.crt")
    with pytest.raises(ImproperlyConfigured, match="KAFKA_CA=.*no existe"):
        kafka.productor()


def test_en_los_tests_el_relay_no_tiene_credenciales():
    """config/settings/test.py: cada test que lo necesita le da un usuario de usar y tirar."""
    from django.conf import settings

    assert settings.KAFKA_USUARIO == "" and settings.KAFKA_CONTRASENA == ""


def test_una_credencial_rechazada_va_al_log_como_error(caplog):
    caplog.set_level(logging.WARNING, logger="eventos.infrastructure.messaging.kafka")
    kafka._error(KafkaError(KafkaError._AUTHENTICATION, "SASL authentication error: invalid credentials"))
    kafka._error(KafkaError(KafkaError._TRANSPORT, "Connection refused"))
    assert [(r.levelname, r.getMessage()) for r in caplog.records] == [
        ("ERROR", "Kafka rechaza las credenciales: SASL authentication error: invalid credentials"),
        ("WARNING", "Kafka: Connection refused"),
    ]


# ── El catálogo (infra/kafka/aprovisionar.py) ──
def test_el_catalogo_usa_los_topics_de_crear_topics():
    n = broker.script().Nombres()
    assert {*n.eventos, n.aparcados} == set(kafka.TOPICS)


def test_el_catalogo_usa_los_nombres_de_estadisticas():
    """Los de estadisticas/ajustes.py (otro proyecto, otro entorno virtual: se leen del archivo)."""
    ajustes = (broker.RAIZ / "estadisticas" / "estadisticas" / "ajustes.py").read_text()
    valor = {m[0]: m[1] for m in re.findall(r'^\s+(\w+): str = "([^"]*)"', ajustes, re.M)}
    n = broker.script().Nombres()
    assert (valor["kafka_grupo"], valor["topic_dlq"]) == (n.grupo, n.aparcados)
    assert (valor["topic_movimientos"], valor["topic_membresias"], valor["topic_sesiones"]) == n.eventos
    reintentos = broker.RAIZ / "estadisticas" / "estadisticas" / "infrastructure" / "consumer" / "reintentos_kafka.py"
    assert '"group.id": f"{a.kafka_grupo}-reintentos"' in reintentos.read_text()
    assert n.grupo_reintentos == f"{n.grupo}-reintentos"


def _operaciones(usuario: str) -> dict[tuple[str, str], set[str]]:
    a = broker.script()
    resultado: dict[tuple[str, str], set[str]] = {}
    for p in a.permisos(usuario):
        resultado.setdefault((p.recurso, p.nombre), set()).update(p.operaciones)
    return resultado


def test_solo_el_relay_escribe_eventos_y_solo_estadisticas_su_dlq():
    n = broker.script().Nombres()
    escriben = {
        (u, nombre)
        for u in broker.script().USUARIOS
        for (recurso, nombre), ops in _operaciones(u).items()
        if recurso == "topic" and "WRITE" in ops
    }
    assert escriben == {("gastos-relay", t) for t in n.eventos} | {("estadisticas", n.aparcados)}


def test_nadie_del_catalogo_crea_altera_ni_es_todo():
    """Crear topics, cambiar su configuración o las ACLs, y ALL: solo el admin (super user)."""
    peligrosas = {"CREATE", "ALTER", "ALTER_CONFIGS", "ALL", "CLUSTER_ACTION", "IDEMPOTENT_WRITE"}
    for usuario in broker.script().USUARIOS:
        for ops in _operaciones(usuario).values():
            assert not ops & peligrosas, usuario


def test_el_relay_no_tiene_nada_mas_que_sus_tres_topics():
    n = broker.script().Nombres()
    assert _operaciones("gastos-relay") == {("topic", t): {"WRITE", "DESCRIBE"} for t in n.eventos}


def test_kafka_ui_es_de_solo_lectura():
    for (_recurso, _nombre), ops in _operaciones("kafka-ui").items():
        assert ops <= {"READ", "DESCRIBE", "DESCRIBE_CONFIGS"}


def test_la_variable_de_cada_contrasena():
    a = broker.script()
    assert [a.variable(u) for u in a.USUARIOS] == [
        "KAFKA_CONTRASENA_GASTOS_RELAY",
        "KAFKA_CONTRASENA_ESTADISTICAS",
        "KAFKA_CONTRASENA_KAFKA_UI",
    ]
    assert a.contrasenas({"KAFKA_CONTRASENA_GASTOS_RELAY": "x", "KAFKA_CONTRASENA_KAFKA_UI": ""}) == {
        "gastos-relay": "x"
    }


# ── Las credenciales de desarrollo ──
def test_desarrollo_genera_las_que_faltan_y_conserva_las_que_hay(tmp_path):
    a = broker.script()
    salida = tmp_path / "kafka"
    a.preparar_desarrollo(salida)
    antes = a.leer_env(salida / "contrasenas.env")
    assert set(antes) == {"KAFKA_ADMIN_CONTRASENA", *(a.variable(u) for u in a.USUARIOS)}
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{32}", v) for v in antes.values())  # lo que acepta arrancar.sh
    assert len(set(antes.values())) == len(antes)  # una distinta por usuario

    a.preparar_desarrollo(salida)
    assert a.leer_env(salida / "contrasenas.env") == antes  # no las cambia: el broker ya las tiene
    assert stat.S_IMODE(salida.stat().st_mode) == 0o700
    archivos = {p.name: stat.S_IMODE(p.stat().st_mode) for p in salida.iterdir()}
    assert archivos == dict.fromkeys(
        ["contrasenas.env", "broker.env", "admin.env", "relay.env", "estadisticas.env", "kafka-ui.env"], 0o600
    )
    relay = a.leer_env(salida / "relay.env")
    assert relay == {"KAFKA_USUARIO": "gastos-relay", "KAFKA_CONTRASENA": antes["KAFKA_CONTRASENA_GASTOS_RELAY"]}
    assert a.leer_env(salida / "broker.env") == {"ADMIN_CONTRASENA": antes["KAFKA_ADMIN_CONTRASENA"]}
    ui = (salida / "kafka-ui.env").read_text()
    assert f'username="kafka-ui" password="{antes["KAFKA_CONTRASENA_KAFKA_UI"]}"' in ui


def test_desarrollo_no_imprime_contrasenas(tmp_path, capsys, monkeypatch):
    a = broker.script()
    monkeypatch.setattr(a, "DESARROLLO", tmp_path / "infra" / "local" / "kafka")
    monkeypatch.setattr(a, "RAIZ", tmp_path)
    assert a.main(["desarrollo"]) == 0
    salida = capsys.readouterr().out
    for v in a.leer_env(tmp_path / "infra" / "local" / "kafka" / "contrasenas.env").values():
        assert v not in salida
