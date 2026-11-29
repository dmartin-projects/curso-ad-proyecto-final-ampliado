"""La traza cruza de Django al servicio por la cabecera `traceparent` del mensaje (módulos 84, 85 y 89).

Se prueba el adapter de OpenTelemetry (TrazasOTel) con el use case de verdad y los demás ports en memoria:
para esto no hacen falta ni Kafka ni PostgreSQL.
"""

import pytest

from estadisticas.infrastructure.telemetry.trazas_otel import TrazasOTel
from tests.fakes.mundo import Mundo, lote, mensaje, movimiento


@pytest.fixture
def spans(telemetria):
    return telemetria._trazas  # el exportador en memoria (tests/conftest.py)


@pytest.mark.anyio
async def test_el_span_de_procesar_cuelga_del_de_publicar(spans):
    traza, padre = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"
    mundo = Mundo()
    mensaje = movimiento(7, offset=41, traceparent=f"00-{traza}-{padre}-01")
    await mundo.procesar_lote(trazas=TrazasOTel()).ejecutar(lote([mensaje]))
    [span] = [s for s in spans.get_finished_spans() if s.name == "process gastos.movimientos"]
    assert f"{span.context.trace_id:032x}" == traza  # la misma traza que la petición a Django
    assert f"{span.parent.span_id:016x}" == padre  # hija del span de publicación del relay
    assert span.attributes["messaging.kafka.offset"] == 41
    assert span.attributes["messaging.kafka.message.key"] == "7"
    assert span.attributes["estadisticas.resultado"] == "guardado"


@pytest.mark.anyio
async def test_modulo_124_el_red_de_kafka_cuenta_lo_aparcado_como_error(spans, nuevas):
    """Cuenta INTENTOS, como los spans: un lote con un venenoso se aplica deprisa, falla en él (se deshace entero)
    y se repite con cuidado. El bueno sale dos veces; el venenoso, una con la excepción del primer intento y otra
    aparcado."""
    mundo = Mundo()
    roto = mensaje("gastos.movimientos", "8", b"{no es json", 1, offset=42)  # nunca se podrá aplicar: aparcado
    await mundo.procesar_lote(trazas=TrazasOTel()).ejecutar(lote([movimiento(7, offset=41), roto]))
    base = (("gastos.camino", "kafka"), ("gastos.operacion", "gastos.movimientos"))
    assert nuevas() == {
        (*base, ("resultado", "ok")): 2,
        (("error.type", "_HayVenenososException"), *base, ("resultado", "error")): 1,
        (("error.type", "aparcado"), *base, ("resultado", "error")): 1,
    }


def test_la_api_da_un_span_por_consulta(telemetria):
    """El motor asíncrono también: el instrumentor envolvió create_async_engine, y el lifespan lo llama después."""
    from fastapi.testclient import TestClient

    from estadisticas.api import app

    with TestClient(app) as cliente:  # el lifespan crea el motor ahora, con la telemetría ya configurada
        assert cliente.get("/estadisticas/v1/salud").status_code == 200
    consultas = [s.attributes.get("db.statement", "") for s in telemetria.spans()]
    assert any(c.startswith("SELECT max(progreso.marca)") for c in consultas)  # la de /salud, con la AsyncSession
