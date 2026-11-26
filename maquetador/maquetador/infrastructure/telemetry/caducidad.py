# maquetador/infrastructure/telemetry/caducidad.py — cuántos días le quedan a su certificado (módulo 120)
#
# Un gauge observable, gastos.tls.dias_restantes (en Prometheus, gastos_tls_dias_restantes), con una serie por
# certificado: el suyo (tipo=servicio) y cada CA de su ca.crt (tipo=ca). El SDK lo lee al exportar; se lee del disco
# cada vez, así que también ve un certificado que se cambió sin reiniciar. La alerta de Grafana (reglas.yaml) salta por
# debajo de 14 días: rotar es volver a emitir (infra/ca/crear.py) y desplegar.
import logging
from datetime import UTC, datetime
from pathlib import Path

from cryptography import x509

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


def registrar(directorio: Path) -> None:
    from opentelemetry import metrics
    from opentelemetry.metrics import Observation

    def observar(_opciones):
        try:
            for dias, atributos in dias_restantes(directorio):
                yield Observation(dias, atributos)
        except (OSError, ValueError):  # sin dato, un hueco en la gráfica (y el servicio ni habría arrancado)
            logger.warning("No se pudieron leer los certificados de %s", directorio, exc_info=True)

    metrics.get_meter("gastos.tls").create_observable_gauge(
        NOMBRE, callbacks=[observar], unit="{dia}", description="Días que le quedan a cada certificado de TLS"
    )
