# core/infrastructure/rabbitmq/conexion.py — la conexión a RabbitMQ de cada proceso de Django (módulo 122)
#
# TLS con solo nuestra CA y el nombre del broker comprobado, y dentro del TLS el usuario y la contraseña del proceso
# (SASL PLAIN). Nadie se conecta en claro (el broker no escucha en el 5672) ni sin credenciales. La usan Celery (su
# usuario en el vhost "/", config/settings/base.py), el relay del outbox (gastos-comandos) y quien escucha las
# respuestas del maquetador (gastos-respuestas), cada uno con lo suyo en /servicios.
#
# Sin Django al importar: config/settings/base.py usa opciones_tls() para Celery.
from pathlib import Path
from urllib.parse import quote

SERVICIOS = "/servicios"  # el vhost de los mensajes entre servicios (infra/rabbitmq/definitions.json)


def opciones_tls(ca: str | Path, servidor: str) -> dict:
    """El `ssl` de py-amqp (lo que usan kombu y Celery): un contexto con SOLO nuestra CA (sin las del sistema: un
    certificado de una CA pública para «rabbitmq» no vale) y el nombre del broker comprobado contra su SAN.

    🔎 Con `ssl=True`, py-amqp confía en las CA del sistema; y con {"context": {...}}, si no se le pasa
    check_hostname=True, lo deja en None (no comprueba el nombre), aunque create_default_context lo traiga activado."""
    return {"context": {"cafile": str(ca), "check_hostname": True}, "server_hostname": servidor}


def url(usuario: str, contrasena: str, servidor: str, puerto: int, vhost: str) -> str:
    """amqps://… con el usuario y la contraseña escapados (una contraseña con «/» o «@» rompería la URL)."""
    return f"amqps://{quote(usuario, safe='')}:{quote(contrasena, safe='')}@{servidor}:{puerto}/{quote(vhost, safe='')}"


def conexion(usuario: str, contrasena: str, *, vhost: str = SERVICIOS, variables: str = "", timeout: float = 10):
    """Una kombu.Connection a /servicios con el usuario del proceso. Sin usuario, contraseña o CA no hay conexión:
    ImproperlyConfigured (el proceso no arranca)."""
    from django.conf import settings
    from django.core.exceptions import ImproperlyConfigured
    from kombu import Connection

    if not usuario or not contrasena:
        raise ImproperlyConfigured(
            f"RabbitMQ: faltan {variables or 'el usuario y la contraseña'} "
            "(en desarrollo, uv run infra/rabbitmq/definiciones.py desarrollo)"
        )
    ca = Path(settings.RABBITMQ_CA)
    if not ca.is_file():
        raise ImproperlyConfigured(f"RABBITMQ_CA={ca}: no existe (el certificado de la CA interna, módulo 120)")
    return Connection(
        url(usuario, contrasena, settings.RABBITMQ_HOST, settings.RABBITMQ_PUERTO, vhost),
        ssl=opciones_tls(ca, settings.RABBITMQ_HOST),
        connect_timeout=timeout,
        # Publisher confirms en todos los canales: basic_publish espera a que el broker diga que lo tiene (en una
        # quorum queue: en disco). Un nack (o un mensaje sin cola, con mandatory) es una excepción, no un silencio
        transport_options={"confirm_publish": True},
        heartbeat=30,
    )
