# core/infrastructure/telemetry/red.py — las métricas RED (rate, errors, duration) de cada camino entre servicios
# (módulo 124)
#
# Dos histogramas, en segundos, con la MISMA convención en los tres servicios (maquetador y estadísticas tienen su
# copia en infrastructure/telemetry/red.py):
#
#   gastos.camino.cliente.duracion    quien llama o publica: Django → maquetador (grpc), Django → estadísticas
#                                     (rest-m2m, rest-obo), el relay → RabbitMQ (amqp) y → Kafka (kafka), el
#                                     maquetador → la cola de respuestas (amqp)
#   gastos.camino.servidor.duracion   quien atiende o consume: el maquetador (grpc, amqp), estadísticas (rest-m2m,
#                                     rest-obo, kafka) y Django con las respuestas del maquetador (amqp)
#
# Atributos: gastos.camino, gastos.operacion (el método, el endpoint, el tipo de mensaje), gastos.destino (solo en el
# cliente: a quién llama), resultado (ok | error) y error.type si falló (el código de gRPC, el estado HTTP, el motivo:
# dlq, circuito_abierto…). Con un histograma salen las tres letras: R = rate(…_count), E = rate(…_count{resultado=
# "error"}) / R, D = histogram_quantile(0.95, …_bucket).
#
# Por qué nombres propios y no los de las convenciones semánticas (rpc.client.call.duration,
# http.client.request.duration…): las instrumentaciones automáticas ya emiten esos (httpx, Django, FastAPI) sin saber
# el camino ni la identidad (M2M u OBO), y el mismo nombre con otros atributos se sumaría dos veces en Prometheus.
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from opentelemetry import metrics

CLIENTE, SERVIDOR = "cliente", "servidor"
GRPC, REST_M2M, REST_OBO, AMQP, KAFKA = "grpc", "rest-m2m", "rest-obo", "amqp", "kafka"
# Del milisegundo (un mensaje que se descarta) a los 30 s (un PDF grande con la cola llena)
CUBOS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)

_medidor = metrics.get_meter("gastos.caminos")
_histogramas = {
    lado: _medidor.create_histogram(
        f"gastos.camino.{lado}.duracion",
        unit="s",
        description=f"Duración de cada llamada o mensaje entre servicios, del lado del {lado}",
        explicit_bucket_boundaries_advisory=CUBOS,
    )
    for lado in (CLIENTE, SERVIDOR)
}


@dataclass(slots=True)
class Medida:
    """Lo que el código medido puede precisar antes de que termine: el error que tiene que constar (aunque no haya
    excepción, como un mensaje que va a la DLQ) o más atributos."""

    error: str | None = None
    atributos: dict | None = None


def tipo_de_error(e: BaseException) -> str:
    """El código de estado de gRPC si lo hay en la cadena de causas (un RpcError, con code()); si no, la clase."""
    actual: BaseException | None = e
    while actual is not None:
        codigo = getattr(actual, "code", None)
        if callable(codigo):
            try:
                return codigo().name
            except Exception:  # noqa: BLE001 — un code() que no es el de gRPC: no sirve como tipo
                pass
        actual = actual.__cause__
    return type(e).__name__


@contextmanager
def medir(lado: str, camino: str, operacion: str, *, destino: str | None = None) -> Iterator[Medida]:
    medida = Medida()
    inicio = time.perf_counter()
    try:
        yield medida
    except BaseException as e:
        medida.error = medida.error or tipo_de_error(e)
        raise
    finally:
        registrar(
            lado, camino, operacion, time.perf_counter() - inicio, destino=destino, error=medida.error,
            atributos=medida.atributos,
        )  # fmt: skip


def registrar(
    lado: str,
    camino: str,
    operacion: str,
    segundos: float,
    *,
    destino: str | None = None,
    error: str | None = None,
    atributos: dict | None = None,
) -> None:
    """Una medida ya tomada (la latencia que da el propio cliente, como la confirmación de Kafka)."""
    todos = {"gastos.camino": camino, "gastos.operacion": operacion, "resultado": "ok"}
    if destino is not None:
        todos["gastos.destino"] = destino
    if error is not None:
        todos["resultado"], todos["error.type"] = "error", error
    _histogramas[lado].record(segundos, todos | (atributos or {}))
