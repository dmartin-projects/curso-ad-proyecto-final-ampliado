# core/infrastructure/telemetry/caducidad_tls.py — cuántos días le quedan al certificado de gastos-backend (módulo 120)
#
# Un gauge observable, gastos.tls.dias_restantes (en Prometheus, gastos_tls_dias_restantes), con una serie por
# certificado: el suyo (tipo=servicio) y cada CA de su ca.crt (tipo=ca). El mismo nombre en el maquetador y en
# estadísticas: una sola alerta de Grafana (reglas.yaml), por debajo de 14 días. Lo exporta un solo proceso (Beat, en
# producción: METRICAS_GLOBALES), porque todos los de Django tienen el mismo certificado.
import logging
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


def _observar(_opciones):
    try:
        for dias, atributos in dias_restantes(Path(settings.GASTOS_BACKEND_TLS_DIR)):
            yield Observation(dias, atributos)
    except (OSError, ValueError):  # sin certificado (no se llama a otros servicios): sin dato, no un 0 falso
        logger.debug("Sin certificado de gastos-backend en %s", settings.GASTOS_BACKEND_TLS_DIR)


def registrar() -> None:
    if not telemetria.metricas_globales():
        return
    metrics.get_meter("gastos.tls").create_observable_gauge(
        NOMBRE, callbacks=[_observar], unit="{dia}", description="Días que le quedan a cada certificado de TLS"
    )
