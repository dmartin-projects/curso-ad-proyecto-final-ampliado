# informes/infrastructure/estadisticas/estadisticas_por_http.py — IEstadisticasDelInforme por REST (módulos 119 y 123)
#
# REST SÍNCRONO entre dos servicios propios, con una de las dos identidades de Django (el httpx.Auth que le da el
# container):
# - en su propio nombre (client credentials, AuthDeServicio), sin persona detrás: el informe del día 1. Estadísticas
#   se fía de gastos-backend (trusted subsystem);
# - en nombre de la persona que espera (token exchange, AuthDelegada, módulo 123): la vista previa. Estadísticas
#   comprueba que ESA persona es miembro del hogar.
# El adapter no sabe cuál lleva: la misma llamada, el mismo contrato. Es el endpoint interno de estadísticas
# GET /estadisticas/v1/interno/hogares/{id}/resumen-informe?mes=AAAA-MM, y lo fija Pact (tests/contratos/).
#
# Lo que añade una llamada por la red:
# - mTLS (módulo 120): el certificado de cliente de gastos-backend, y el de estadísticas comprobado con nuestras CA (y
#   su nombre); el endpoint interno solo se sirve así, en su propio puerto;
# - el token, en cada petición, con el httpx.Auth (de core): el de servicio, ante un 401 invalid_token, lo tira y
#   repite UNA vez;
# - un timeout corto (2 s): es una sección del informe, no el informe;
# - reintentos SOLO de lo transitorio (no se pudo conectar, se agotó el tiempo, 502/503/504), con backoff exponencial y
#   jitter (full jitter: un tiempo al azar entre 0 y el máximo de ese intento). Un 4xx no se reintenta: repetirlo da lo
#   mismo (y un 401/403 es configuración);
# - un circuit breaker por destino (el de core, en Redis): con estadísticas caído, los informes del día 1 no esperan
#   cada uno sus reintentos;
# - y los fallos traducidos a EstadisticasNoDisponiblesException, con la que el use case se degrada.
import logging
import random
import time
from datetime import date
from decimal import Decimal

import httpx
from opentelemetry import trace

from core.domain.exceptions.token_de_servicio_no_disponible_exception import TokenDeServicioNoDisponibleException
from core.domain.exceptions.token_de_servicio_rechazado_exception import TokenDeServicioRechazadoException
from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.cache.circuito_abierto_exception import CircuitoAbiertoException
from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio
from core.infrastructure.telemetry import red
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.domain.read_models.datos_del_informe import (
    DiaDeMasGastoDelInforme,
    EstadisticasDelInforme,
    MesDeTendenciaDelInforme,
)

logger = logging.getLogger(__name__)
tracer = trace.get_tracer("gastos.informes")
# Los scopes de cada identidad ante el endpoint interno: el de servicio (trusted subsystem) y, en nombre de una
# persona (módulo 123), leer sus datos, como el resto de su API
SCOPES_DE_SERVICIO = frozenset({"estadisticas:informes"})
SCOPES_EN_NOMBRE_DE = frozenset({"gastos:leer"})
TRANSITORIOS = {502, 503, 504}
RUTA = "/estadisticas/v1/interno/hogares/{hogar_id}/resumen-informe"


class Transitorio(Exception):  # noqa: N818 — lo que cuenta para el circuito: «no está», no «ha dicho que no»
    pass


class EstadisticasPorHttp(IEstadisticasDelInforme):
    def __init__(
        self,
        url: str,
        *,
        auth: httpx.Auth,  # quién llama: AuthDeServicio (en su nombre) o AuthDelegada (en el de una persona)
        camino: str = red.REST_M2M,  # módulo 124: el de las métricas RED (rest-m2m o rest-obo, el de la identidad)
        circuito: CircuitBreaker,
        tls: TlsDeServicio | None = None,  # None: sin certificado de cliente (solo los tests con un transporte propio)
        timeout: float = 2.0,
        intentos: int = 3,
        espera: float = 0.2,  # el máximo del primer reintento; se dobla en cada uno
        transporte: httpx.BaseTransport | None = None,  # los tests (y Pact): otro destino sin cambiar nada más
        dormir=time.sleep,
        azar=random.uniform,
    ):
        self.url, self.circuito, self.timeout, self.intentos, self.espera = url, circuito, timeout, intentos, espera
        self.auth, self.camino = auth, camino
        self._verify = tls.contexto_ssl if tls else True
        self._transporte, self._dormir, self._azar = transporte, dormir, azar

    def del_mes(self, hogar_id: int, mes: Mes) -> EstadisticasDelInforme:
        # Módulo 124: un span que agrupa los intentos (cada uno, su span de httpx con el traceparent) y dice con qué
        # identidad se pide; y el RED del camino, con el estado HTTP o el motivo del último fallo
        with (
            tracer.start_as_current_span(
                "estadisticas resumen-informe",
                attributes={"gastos.camino": self.camino, "peer.service": "estadisticas"},
            ),
            red.medir(red.CLIENTE, self.camino, "resumen-informe", destino="estadisticas") as medida,
        ):
            try:
                cuerpo = self.circuito.llamar(self._pedir, hogar_id, mes, medida)
            except CircuitoAbiertoException as e:
                medida.error = "circuito_abierto"
                raise EstadisticasNoDisponiblesException(f"{self.url}: circuito abierto") from e
            except Transitorio as e:
                raise EstadisticasNoDisponiblesException(f"{self.url}: {e}") from e
        try:
            return _a_read_model(cuerpo)
        except (KeyError, TypeError, ValueError, ArithmeticError) as e:  # contestó, pero no lo del contrato
            logger.error("Estadísticas %s: una respuesta que no es la del contrato (%s)", self.url, e)
            raise EstadisticasNoDisponiblesException(f"{self.url}: respuesta inesperada") from e

    def _pedir(self, hogar_id: int, mes: Mes, medida: red.Medida) -> dict:
        detalle = ""
        for intento in range(1, self.intentos + 1):
            try:
                with httpx.Client(
                    base_url=self.url,
                    auth=self.auth,
                    timeout=self.timeout,
                    verify=self._verify,
                    transport=self._transporte,
                ) as http:
                    r = http.get(RUTA.format(hogar_id=hogar_id), params={"mes": str(mes)})
                motivo = f"HTTP {r.status_code}"
                if r.status_code == 200:
                    medida.error = None  # un reintento que acaba bien es una llamada buena
                    return r.json()
                medida.error = str(r.status_code)
                if r.status_code not in TRANSITORIOS:
                    # Un 401/403 (el token o el scope: configuración), un 404 o un 422: repetirlo da lo mismo. Para el
                    # circuito, «contestó»: no lo abre
                    logger.error("Estadísticas %s: %s %s", self.url, r.status_code, r.text[:200])
                    raise EstadisticasNoDisponiblesException(f"{self.url}: {motivo}")
            except httpx.TransportError as e:  # no se pudo conectar, se agotó el tiempo, se cortó…
                # (también un handshake de TLS que no termina: un certificado que el otro lado no acepta)
                motivo, detalle = type(e).__name__, str(e)
                medida.error = motivo
            except TokenDeServicioNoDisponibleException:  # sin token tampoco se puede llamar: transitorio
                motivo = medida.error = "sin token de servicio"
            except TokenDeServicioRechazadoException as e:
                medida.error = "token_rechazado"
                logger.error("Estadísticas %s: el authorization server no da el token (%s)", self.url, e)
                raise EstadisticasNoDisponiblesException(f"{self.url}: token rechazado") from e
            if intento < self.intentos:
                self._dormir(self._azar(0, self.espera * 2 ** (intento - 1)))  # full jitter
        logger.warning("Estadísticas %s: %s tras %s intentos %s", self.url, motivo, self.intentos, detalle)
        raise Transitorio(motivo)


def _decimal(texto) -> Decimal:
    valor = Decimal(str(texto))
    if not valor.is_finite():
        raise ValueError(f"{texto!r} no es un importe")
    return valor


def _a_read_model(cuerpo: dict) -> EstadisticasDelInforme:
    """Del JSON del contrato al read model de los informes (el anti-corruption layer: otro servicio, otras palabras)."""
    tendencia = tuple(
        MesDeTendenciaDelInforme(
            mes=date.fromisoformat(f"{m['mes']}-01"),
            gastos=_decimal(m["gastos"]),
            ingresos=_decimal(m["ingresos"]),
            ahorro=_decimal(m["ahorro"]),
        )
        for m in cuerpo["tendencia"]
    )
    dia = cuerpo["dia_de_mas_gasto"]
    if dia is not None and not 1 <= int(dia["dia"]) <= 7:
        raise ValueError(f"día {dia['dia']!r}")
    return EstadisticasDelInforme(
        tendencia=tendencia,
        dia_de_mas_gasto=None
        if dia is None
        else DiaDeMasGastoDelInforme(int(dia["dia"]), _decimal(dia["gasto_medio"])),
    )
