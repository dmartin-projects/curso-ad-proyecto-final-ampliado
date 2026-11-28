# informes/infrastructure/metrics/metricas_circuitos.py — el estado de los circuit breakers entre servicios (módulo 124)
#
# gastos.circuito.abierto{circuito}: 1 mientras el circuito de ese destino no ha vuelto a cerrar: abierto (Django no
# llama: el informe sale sin la sección de estadísticas, la vista previa contesta 503) o semiabierto (la próxima llamada
# es la de prueba; sin tráfico, se queda así), 0 si está cerrado. Solo «abierto» valdría 1 los 30 s que siguen a cada
# fallo, y con poco tráfico la alerta no vería nunca 5 minutos seguidos. El estado vive en Redis (CircuitBreaker), así
# que lo puede leer un proceso que nunca llama: lo exporta uno solo, el de las métricas globales (Beat en producción).
# Alerta: más de 5 minutos sin cerrar (reglas.yaml). Abierto un rato es el breaker haciendo su trabajo; tanto, un
# destino caído de verdad.
from django.conf import settings
from opentelemetry import metrics
from opentelemetry.instrumentation.utils import suppress_instrumentation
from opentelemetry.metrics import Observation

from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.telemetry import telemetria
from informes.infrastructure import container


def circuitos() -> dict[str, CircuitBreaker]:
    """Los de los destinos configurados, los mismos que usa el container (la misma clave en Redis)."""
    todos = {"maquetador": container.circuito_del_maquetador(settings.MAQUETADOR_GRPC_DESTINO)}
    if settings.INFORMES_ESTADISTICAS_URL:
        todos["estadisticas"] = container.circuito_de_estadisticas(settings.INFORMES_ESTADISTICAS_URL)
    return todos


def observar(_opciones):
    try:
        with suppress_instrumentation():  # una lectura de Redis por minuto: sin traza propia
            estados = {nombre: not c.cerrado for nombre, c in circuitos().items()}
    except Exception:  # sin Redis no hay dato: un hueco en la gráfica, no un «cerrado» falso
        return
    for nombre, abierto in estados.items():
        yield Observation(1 if abierto else 0, {"circuito": nombre})


def registrar() -> None:
    if not telemetria.metricas_globales():
        return
    metrics.get_meter("gastos.informes").create_observable_gauge(
        "gastos.circuito.abierto",
        callbacks=[observar],  # sin unidad: con "1", Prometheus le añadiría _ratio al nombre
        description="1 si el circuit breaker de ese destino no ha vuelto a cerrar (abierto o semiabierto)",
    )
