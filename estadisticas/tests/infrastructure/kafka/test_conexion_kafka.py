"""Módulo 121: cómo se conecta estadísticas a Kafka. Sin credenciales no arranca; con las suyas, solo hace lo suyo."""

import uuid

import pytest
from pydantic import SecretStr

from estadisticas.ajustes import Ajustes, ajustes
from estadisticas.application.shared.dtos.mensaje_input_dto import MensajeInputDTO
from estadisticas.infrastructure.consumer import consumidor_kafka
from estadisticas.infrastructure.kafka.conexion import KafkaSinConfigurar, config_kafka
from estadisticas.infrastructure.messaging.aparcados_kafka import AparcadosKafka
from estadisticas.infrastructure.metrics import retraso_consumidor
from tests.infrastructure import broker_kafka


def _ajustes(**cambios) -> Ajustes:
    """Sin leer .env ni el de desarrollo: solo lo que dice el test."""
    datos = {
        "kafka_usuario": "estadisticas",
        "kafka_contrasena": "secreta",
        "kafka_ca": broker_kafka.RAIZ / "README.md",
    }
    return Ajustes(_env_file=None, **(datos | cambios))


def test_sasl_ssl_con_scram_su_usuario_y_solo_nuestra_ca():
    a = _ajustes(kafka_bootstrap_servers="kafka:9092")
    assert config_kafka(a) == {
        "bootstrap.servers": "kafka:9092",
        "security.protocol": "SASL_SSL",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": "estadisticas",
        "sasl.password": "secreta",
        "ssl.ca.location": str(broker_kafka.RAIZ / "README.md"),
        "ssl.endpoint.identification.algorithm": "https",
        "client.id": "estadisticas",
    }


@pytest.mark.parametrize("cambios", [{"kafka_usuario": ""}, {"kafka_contrasena": ""}])
def test_sin_credenciales_no_hay_conexion(cambios):
    with pytest.raises(KafkaSinConfigurar, match="Faltan KAFKA_USUARIO y KAFKA_CONTRASENA"):
        config_kafka(_ajustes(**cambios))


@pytest.mark.parametrize("ca", [None, "/no/existe/ca.crt"])
def test_sin_la_ca_no_hay_conexion(ca):
    with pytest.raises(KafkaSinConfigurar, match="KAFKA_CA"):
        config_kafka(_ajustes(kafka_ca=ca))


def test_la_contrasena_no_sale_en_la_representacion_de_los_ajustes():
    assert "secreta" not in repr(_ajustes())


def test_sin_credenciales_el_consumidor_no_arranca(monkeypatch):
    monkeypatch.setattr(ajustes(), "kafka_contrasena", SecretStr(""))
    with pytest.raises(KafkaSinConfigurar):
        consumidor_kafka.crear_consumidor()


def test_sin_credenciales_la_api_con_metricas_no_arranca(monkeypatch):
    """La métrica del retraso monta su conexión al registrarse: sin credenciales, la API no llega a servir."""
    monkeypatch.setattr(ajustes(), "kafka_usuario", "")
    with pytest.raises(KafkaSinConfigurar):
        retraso_consumidor.registrar_metrica()


# ── Contra el broker: lo que el usuario de estadísticas NO puede hacer (fixture topics, en ../conftest.py) ──


def _mensaje(topic: str) -> MensajeInputDTO:
    from datetime import UTC, datetime

    return MensajeInputDTO(
        topic=topic, particion=0, offset=0, clave="1", valor=b"{}", marca=datetime.now(UTC), cabeceras={}
    )


def test_el_adaptador_de_la_dlq_no_puede_escribir_en_gastos_movimientos(topics):
    """El mismo código que aparca, con la conexión del servicio, apuntando a un topic de eventos: el broker lo niega
    y confirmar() lanza (el use case no da el lote por bueno)."""
    a = ajustes()
    intruso = AparcadosKafka({**config_kafka(a), "log_level": 0, "delivery.timeout.ms": 10_000}, a.topic_movimientos)
    intruso.aparcar(_mensaje(a.topic_movimientos), ValueError("prueba"))
    with pytest.raises(RuntimeError, match="TOPIC_AUTHORIZATION_FAILED"):
        intruso.confirmar()


def test_el_adaptador_de_la_dlq_si_escribe_en_la_suya(topics):
    a = ajustes()
    aparcados = AparcadosKafka(config_kafka(a), a.topic_dlq)
    aparcados.aparcar(_mensaje(a.topic_movimientos), ValueError("prueba"))
    aparcados.confirmar()


def test_el_consumidor_con_otro_grupo_no_lee(topics, monkeypatch):
    from confluent_kafka import KafkaError, Producer

    p = Producer(broker_kafka.config_admin())
    p.produce(topics, key=b"1", value=b"{}")
    assert p.flush(10) == 0
    monkeypatch.setattr(ajustes(), "kafka_grupo", f"otro-grupo-{uuid.uuid4().hex[:6]}")
    c = consumidor_kafka.crear_consumidor()
    c.subscribe([topics])
    errores = []
    for _ in range(20):
        m = c.poll(0.5)
        if m is not None and m.error():
            errores.append(m.error().code())
            break
    c.close()
    assert errores == [KafkaError.GROUP_AUTHORIZATION_FAILED]


def test_con_la_contrasena_de_otro_no_entra(topics, monkeypatch):
    from confluent_kafka import KafkaException

    monkeypatch.setattr(ajustes(), "kafka_contrasena", SecretStr("la-de-otro-servicio-la-de-otro"))
    with pytest.raises(KafkaException):
        retraso_consumidor.retraso(timeout=3, conexion={**config_kafka(ajustes()), "log_level": 0})
