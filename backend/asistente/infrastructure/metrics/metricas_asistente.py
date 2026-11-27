# asistente/infrastructure/metrics/metricas_asistente.py — los hogares sin cuota (98) y las valoraciones de la última
# semana por versión del prompt (103)
#
# Como los tickets atascados (módulo 84): un gauge observable que se LEE al exportar. Lo exporta un solo proceso
# (metricas_globales(), módulo 84); en Grafana, max(), por si un despliegue deja dos a la vez.

from decimal import Decimal

from django.db import connection
from opentelemetry import metrics
from opentelemetry.metrics import Observation

from asistente.application.contar_hogares_sin_cuota_use_case.dtos.contar_hogares_sin_cuota_input_dto import (
    ContarHogaresSinCuotaInputDTO,
)
from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_input_dto import (
    InformeDeValoracionesInputDTO,
)
from asistente.infrastructure import container
from core.infrastructure.telemetry import telemetria


def _observar(_opciones):
    try:
        yield Observation(container.contar_hogares_sin_cuota().ejecutar(ContarHogaresSinCuotaInputDTO()))
    except Exception:  # sin base de datos no hay dato: un hueco, no un cero falso
        return
    finally:
        if not connection.in_atomic_block:  # el hilo del SDK no pasa por el ciclo de una petición
            connection.close()


def _cerca(_opciones):
    """Ejercicio 2: los que ya han gastado el 80 % de la cuota del mes. Un aviso antes de que nadie se quede sin."""
    try:
        yield Observation(container.contar_hogares_sin_cuota().ejecutar(ContarHogaresSinCuotaInputDTO(Decimal("0.8"))))
    except Exception:
        return
    finally:
        if not connection.in_atomic_block:
            connection.close()


def _valoraciones(_opciones):
    """Módulo 103: 👍 y 👎 de los últimos 7 días, por versión del prompt (pocas: las publicadas). Sin hogares ni
    personas en las etiquetas. En Grafana, la proporción de 👎 de cada versión: si una versión nueva la sube, se ve."""
    try:
        informe = container.informe_de_valoraciones().ejecutar(InformeDeValoracionesInputDTO(dias=7, pendientes=0))
    except Exception:
        return
    finally:
        if not connection.in_atomic_block:
            connection.close()
    for v in informe.por_version:
        yield Observation(v.bien, {"valor": "bien", "gen_ai.prompt.version": v.prompt or "desconocida"})
        yield Observation(v.mal, {"valor": "mal", "gen_ai.prompt.version": v.prompt or "desconocida"})


def _disponible(_opciones):
    """Ejercicio 3 del 107: 1 si se puede preguntar; 0 si no, con el motivo (apagado, sin_configurar o sin_modelos). Los
    ajustes, Redis (los circuitos) y una fila de la base de datos (el apagado): barato de leer cada vez que se exporta."""
    try:
        estado = container.estado_del_asistente().estado()
    except Exception:  # sin Redis o sin base de datos no se sabe: un hueco
        return
    finally:
        if not connection.in_atomic_block:  # el hilo del SDK no pasa por el ciclo de una petición
            connection.close()
    yield Observation(1 if estado.activo else 0, {"motivo": estado.motivo or "activo"})


def registrar() -> None:
    if not telemetria.metricas_globales():  # un solo proceso las exporta (Beat, en producción; módulo 84)
        return
    metrics.get_meter("gastos.asistente").create_observable_gauge(
        "gastos.asistente.hogares_sin_cuota",
        callbacks=[_observar],
        unit="{hogar}",
        description="Hogares que ya han gastado la cuota del mes de su plan",
    )
    metrics.get_meter("gastos.asistente").create_observable_gauge(
        "gastos.asistente.hogares_cerca_de_cuota",
        callbacks=[_cerca],
        unit="{hogar}",
        description="Hogares que ya han gastado el 80 % de la cuota del mes de su plan (98, ejercicio 2)",
    )
    metrics.get_meter("gastos.asistente").create_observable_gauge(
        "gastos.asistente.valoraciones",
        callbacks=[_valoraciones],
        unit="{valoracion}",
        description="Valoraciones de las respuestas en los últimos 7 días, por valor y versión del prompt (módulo 103)",
    )
    metrics.get_meter("gastos.asistente").create_observable_gauge(
        "gastos.asistente.disponible",
        callbacks=[_disponible],
        unit="1",
        description="1 si el asistente contesta; 0 si está apagado, sin configurar o sin modelos (107, ejercicio 3)",
    )
