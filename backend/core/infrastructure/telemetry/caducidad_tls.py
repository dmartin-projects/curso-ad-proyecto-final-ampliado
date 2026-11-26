# core/infrastructure/telemetry/caducidad_tls.py — cuántos días le quedan al certificado de gastos-backend (módulos 120,
# 121 y 122)
#
# Un gauge observable, gastos.tls.dias_restantes (en Prometheus, gastos_tls_dias_restantes), con una serie por
# certificado: el suyo (tipo=servicio) y cada CA de su ca.crt (tipo=ca). El mismo nombre en el maquetador y en
# estadísticas: una sola alerta de Grafana (reglas.yaml), por debajo de 14 días. Lo exporta un solo proceso (Beat, en
# producción: METRICAS_GLOBALES), porque todos los de Django tienen el mismo certificado.
#
# Módulo 121: y el del broker de Kafka (certificado=kafka). La JVM no exporta esta métrica, y su clave no está en los
# contenedores de Django: se mide el certificado que SIRVE el broker, en un handshake TLS (sin SASL: no manda
# credenciales) contra KAFKA_BOOTSTRAP_SERVERS. Así también se ve un broker que no se reinició tras una rotación.
#
# Módulo 122: y el de RabbitMQ (certificado=rabbitmq), igual: el que sirve en RABBITMQ_HOST:RABBITMQ_PUERTO (sin abrir
# la sesión AMQP: ni usuario ni contraseña), comprobado con RABBITMQ_CA.
import logging
import socket
import ssl
from datetime import UTC, datetime
from pathlib import Path

from cryptography import x509
from django.conf import settings
from opentelemetry import metrics
from opentelemetry.metrics import Observation

from core.infrastructure.telemetry import telemetria

logger = logging.getLogger(__name__)
NOMBRE = "gastos.tls.dias_restantes"


def dias_restantes(directorio: Path, ahora: datetime | None = None) -> list[tuple[float, dict[str, str]]]:
    """[(días, atributos)] de tls.crt y de cada CA de ca.crt. Negativo: ya caducó."""
    ahora = ahora or datetime.now(UTC)
    medidas = []
    for archivo, tipo in (("tls.crt", "servicio"), ("ca.crt", "ca")):
        for c in x509.load_pem_x509_certificates((directorio / archivo).read_bytes()):
            dias = (c.not_valid_after_utc - ahora).total_seconds() / 86400
            cn = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
            medidas.append((round(dias, 2), {"certificado": cn[0].value if cn else "?", "tipo": tipo}))
    return medidas


def dias_del_broker(servidor: str, ca: Path, ahora: datetime | None = None, timeout: float = 3) -> tuple[float, dict]:
    """(días, atributos) del certificado que presenta el broker en `servidor` (host:puerto), comprobado con nuestra CA y
    su nombre: lo mismo que comprueba el relay."""
    host, _, puerto = servidor.split(",")[0].rpartition(":")
    contexto = ssl.create_default_context(cafile=str(ca))
    with (
        socket.create_connection((host, int(puerto)), timeout=timeout) as s,
        contexto.wrap_socket(s, server_hostname=host) as t,
    ):
        c = x509.load_der_x509_certificate(t.getpeercert(binary_form=True))
    dias = (c.not_valid_after_utc - (ahora or datetime.now(UTC))).total_seconds() / 86400
    cn = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
    return round(dias, 2), {"certificado": cn[0].value if cn else "?", "tipo": "servicio"}


def _observar(_opciones):
    try:
        for dias, atributos in dias_restantes(Path(settings.GASTOS_BACKEND_TLS_DIR)):
            yield Observation(dias, atributos)
    except (OSError, ValueError):  # sin certificado (no se llama a otros servicios): sin dato, no un 0 falso
        logger.debug("Sin certificado de gastos-backend en %s", settings.GASTOS_BACKEND_TLS_DIR)
    try:
        yield Observation(*dias_del_broker(settings.KAFKA_BOOTSTRAP_SERVERS, Path(settings.KAFKA_CA)))
    except (OSError, ValueError) as e:  # Kafka caído o un certificado que no vale: sin dato (avisa outbox-atascado)
        logger.warning("No se pudo medir el certificado de Kafka (%s): %s", settings.KAFKA_BOOTSTRAP_SERVERS, e)
    rabbitmq = f"{settings.RABBITMQ_HOST}:{settings.RABBITMQ_PUERTO}"
    try:
        yield Observation(*dias_del_broker(rabbitmq, Path(settings.RABBITMQ_CA)))
    except (OSError, ValueError) as e:  # RabbitMQ caído o un certificado que no vale: sin dato
        logger.warning("No se pudo medir el certificado de RabbitMQ (%s): %s", rabbitmq, e)


def registrar() -> None:
    if not telemetria.metricas_globales():
        return
    metrics.get_meter("gastos.tls").create_observable_gauge(
        NOMBRE, callbacks=[_observar], unit="{dia}", description="Días que le quedan a cada certificado de TLS"
    )
