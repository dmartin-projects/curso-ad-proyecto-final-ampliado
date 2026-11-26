# eventos/infrastructure/messaging/kafka.py — los clientes y los topics de Kafka (módulos 85, 88 y 121)
#
# confluent-kafka envuelve librdkafka, el cliente en C de referencia.
#
# Módulo 121: SASL_SSL. El broker se identifica con su certificado de la CA interna (el cliente comprueba la CA y el
# nombre) y el cliente, con SU usuario SCRAM: el relay escribe los eventos; crear_topics es el administrador. Nadie se
# conecta sin credenciales ni en claro, tampoco en desarrollo.
import logging
from functools import partial
from pathlib import Path

from confluent_kafka import KafkaError
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from eventos.domain.services.mensajes import MEMBRESIAS, MOVIMIENTOS, SESIONES

logger = logging.getLogger(__name__)

# ── Los topics (los crea `manage.py crear_topics`: el broker tiene desactivada la creación automática) ──
# Topics COMPACTADOS: Kafka guarda, para cada clave, al menos el ÚLTIMO mensaje (y borra los anteriores
# poco a poco). Con la clave = id del objeto, el topic es una copia del estado actual de todos los
# objetos: un consumidor nuevo lo lee desde el principio y reconstruye su base de datos entera.
# Un mensaje con valor nulo ("tombstone") dice "este objeto ya no existe"; se borra pasado delete.retention.ms.
COMPACTADO = {
    "cleanup.policy": "compact",
    "min.cleanable.dirty.ratio": "0.1",  # compacta cuando el 10 % del topic son versiones viejas
    "segment.ms": str(24 * 3600 * 1000),  # el segmento activo (el archivo en uso) no se compacta: se cierra cada día
    "delete.retention.ms": str(7 * 24 * 3600 * 1000),  # los tombstones viven 7 días: da tiempo a verlos
}

# Las sesiones cerradas no son un estado que reconstruir: un sid solo sirve los 10 minutos que dura un access token.
# Topic normal (se borra por tiempo), con un día de margen por si el consumidor estuvo parado.
POR_TIEMPO = {"cleanup.policy": "delete", "retention.ms": str(24 * 3600 * 1000)}

TOPICS = {
    # 3 particiones: hasta 3 consumidores del mismo grupo leyendo en paralelo. El orden se garantiza
    # DENTRO de una partición; como la clave es el id del movimiento, todas las versiones de un
    # movimiento van a la misma partición y se leen en el orden en que se publicaron.
    MOVIMIENTOS: {"particiones": 3, "config": COMPACTADO},
    MEMBRESIAS: {"particiones": 1, "config": COMPACTADO},
    # Los mensajes que estadísticas no puede aplicar (su dead letter queue, topic_dlq en estadisticas/ajustes.py;
    # módulo 85, ejercicio 3). Es suyo, pero lo crea crear_topics, como todos: el consumidor solo comprueba al
    # arrancar que existe. Se guardan 30 días: da tiempo a arreglar lo que falla y reintentarlos
    "estadisticas.aparcados": {"particiones": 1, "config": {"retention.ms": str(30 * 24 * 3600 * 1000)}},
    SESIONES: {"particiones": 1, "config": POR_TIEMPO},  # módulo 92
}


def config_base(usuario: str, contrasena: str, *, variables: str = "KAFKA_USUARIO y KAFKA_CONTRASENA") -> dict:
    """La conexión de un cliente: SASL_SSL con SCRAM-SHA-512, solo nuestra CA y el nombre del broker comprobado. Sin
    usuario, contraseña o CA no hay cliente: ImproperlyConfigured (el proceso no arranca)."""
    if not usuario or not contrasena:
        raise ImproperlyConfigured(
            f"Kafka: faltan {variables} (en desarrollo, uv run infra/kafka/aprovisionar.py desarrollo)"
        )
    ca = Path(settings.KAFKA_CA)
    if not ca.is_file():
        raise ImproperlyConfigured(f"KAFKA_CA={ca}: no existe (el certificado de la CA interna, módulo 120)")
    return {
        "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
        "security.protocol": "SASL_SSL",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": usuario,
        "sasl.password": contrasena,
        # Solo nuestra CA (no las del sistema): un certificado de una CA pública para "kafka" no vale
        "ssl.ca.location": str(ca),
        # El nombre al que se conecta tiene que estar en el SAN del certificado (es el valor por defecto de librdkafka
        # desde la 2.0; aquí, explícito: quitarlo tiene que verse en una revisión)
        "ssl.endpoint.identification.algorithm": "https",
        "error_cb": _error,
    }


def _error(error: KafkaError) -> None:
    """Los errores del cliente que no van ligados a un mensaje. Una credencial rechazada no se arregla reintentando:
    al log como error, con su texto (no lleva la contraseña)."""
    if error.code() in (KafkaError._AUTHENTICATION, KafkaError.SASL_AUTHENTICATION_FAILED):
        logger.error("Kafka rechaza las credenciales: %s", error.str())
    else:
        logger.warning("Kafka: %s", error.str())


def config_oauth(audiencia: str) -> dict:
    """Ejercicio 1: SASL/OAUTHBEARER sobre el mismo TLS. librdkafka pide el token a `oauth_cb` al conectar y antes de
    que caduque; el broker lo valida (firma con el JWKS, `iss`, `aud`, `exp`) y su `sub` es el principal de las ACLs."""
    ca = Path(settings.KAFKA_CA)
    if not ca.is_file():
        raise ImproperlyConfigured(f"KAFKA_CA={ca}: no existe (el certificado de la CA interna, módulo 120)")
    return {
        "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
        "security.protocol": "SASL_SSL",
        "sasl.mechanism": "OAUTHBEARER",
        "oauth_cb": partial(token_para_kafka, audiencia),
        "ssl.ca.location": str(ca),
        "ssl.endpoint.identification.algorithm": "https",
        "error_cb": _error,
    }


def token_para_kafka(audiencia: str, _config: str | None = None) -> tuple[str, float]:
    """(token, cuándo caduca): el de gastos-backend para Kafka, de la caché del cliente del 119 (con private_key_jwt).
    El `exp` se lee sin comprobar la firma solo para saber cuándo pedir otro: quien lo valida es el broker."""
    import jwt

    from core.infrastructure.identidad.fabrica import tokens_de_servicio

    token = tokens_de_servicio().token(audiencia, frozenset({"kafka:producir"}))
    return token, float(jwt.decode(token, options={"verify_signature": False})["exp"])


def _conexion_del_relay() -> dict:
    if settings.KAFKA_SASL_MECANISMO == "OAUTHBEARER":
        return config_oauth(settings.KAFKA_OAUTH_AUDIENCIA)
    if settings.KAFKA_SASL_MECANISMO != "SCRAM-SHA-512":
        raise ImproperlyConfigured(f"KAFKA_SASL_MECANISMO={settings.KAFKA_SASL_MECANISMO}: SCRAM-SHA-512 u OAUTHBEARER")
    return config_base(settings.KAFKA_USUARIO, settings.KAFKA_CONTRASENA)


def productor():
    """El del relay del outbox, con SU usuario (KAFKA_USUARIO): solo puede escribir en los topics de eventos. Con
    KAFKA_SASL_MECANISMO=OAUTHBEARER (ejercicio 1), con el token de gastos-backend."""
    from confluent_kafka import Producer

    return Producer(
        {
            **_conexion_del_relay(),
            "client.id": "gastos-relay",
            # Idempotente: si un envío se reintenta (se cortó la red tras llegar al broker), el broker
            # descarta la copia. Sin duplicados por reintentos y con el orden de la partición intacto.
            # Implica acks=all: el broker confirma cuando el mensaje está en todas las réplicas en sincronía.
            "enable.idempotence": True,
            "acks": "all",
            "linger.ms": 20,  # espera hasta 20 ms para juntar mensajes en un lote (menos peticiones)
            "compression.type": "zstd",
            "delivery.timeout.ms": 30_000,  # si en 30 s no se ha podido entregar, el envío falla
        }
    )


def admin():
    """El de crear_topics: el administrador de Kafka (KAFKA_ADMIN_USUARIO), solo en el contenedor kafka-admin."""
    from confluent_kafka.admin import AdminClient

    config = config_base(
        settings.KAFKA_ADMIN_USUARIO,
        settings.KAFKA_ADMIN_CONTRASENA,
        variables="KAFKA_ADMIN_USUARIO y KAFKA_ADMIN_CONTRASENA",
    )
    return AdminClient({**config, "client.id": "gastos-crear-topics"})
