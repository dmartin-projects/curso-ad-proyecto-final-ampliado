"""Las dos puertas del maquetador continúan la traza de quien llama y miden su RED (módulo 124), con OpenTelemetry en
memoria: gRPC con el traceparent en la metadata (como lo pone la instrumentación de Django) y la cola con el
traceparent en las cabeceras del encargo (como lo pone el relay). La respuesta lleva el suyo, para Django."""

import asyncio
import logging

import grpc
import pytest

from maquetador.infrastructure.telemetry import red
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.infrastructure.cola.conftest import (  # noqa: F401 — fixtures
    ajustes,
    almacen,
    consumidor,
    encargo,
    esperar_mensaje,
    mensaje,
    publicar_encargo,
    vhost,
)
from tests.infrastructure.conftest import AUTORIZADO
from tests.infrastructure.grpc.conftest import arrancar, maquetar  # noqa: F401 — arrancar, fixture
from tests.infrastructure.grpc.peticion import peticion

TRAZA, PADRE = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"
TRACEPARENT = f"00-{TRAZA}-{PADRE}-01"
SERVIDOR = "gastos.camino.servidor.duracion"


@pytest.fixture
def nuevas(telemetria):
    """Las medidas de un histograma desde que empezó el test (el lector es acumulativo)."""
    antes = {n: telemetria.metrica(n) for n in (SERVIDOR, "gastos.camino.cliente.duracion")}

    def _nuevas(nombre=SERVIDOR) -> dict:
        return {
            k: n - antes[nombre].get(k, 0) for k, n in telemetria.metrica(nombre).items() if n != antes[nombre].get(k)
        }

    return _nuevas


def de_la_traza(telemetria):
    return [s for s in telemetria.spans() if f"{s.context.trace_id:032x}" == TRAZA]


# ── gRPC ──
async def test_grpc_el_span_del_servidor_cuelga_del_de_django(telemetria, nuevas, arrancar):  # noqa: F811
    canal = await arrancar(GeneradorFake(b"%PDF-1.7 de prueba"))
    await maquetar(canal, peticion(datos_de_octubre()), metadata=(*AUTORIZADO, ("traceparent", TRACEPARENT)))

    [servidor] = [s for s in de_la_traza(telemetria) if s.name.endswith("/MaquetarInforme")]
    assert f"{servidor.parent.span_id:016x}" == PADRE  # el span de cliente de gRPC de Django
    assert "authorization" not in str(servidor.attributes).lower()
    base = (("gastos.camino", "grpc"), ("gastos.operacion", "MaquetarInforme"))
    assert nuevas() == {(*base, ("resultado", "ok")): 1}


async def test_grpc_las_llamadas_rechazadas_tambien_cuentan(telemetria, nuevas, arrancar):  # noqa: F811
    canal = await arrancar(GeneradorFake())
    with pytest.raises(grpc.aio.AioRpcError) as sin_token:
        await maquetar(canal, peticion(datos_de_octubre()), metadata=())
    with pytest.raises(grpc.aio.AioRpcError) as otro_servicio:
        await maquetar(arrancar.conectar("otro-servicio"), peticion(datos_de_octubre()))

    assert sin_token.value.code() is grpc.StatusCode.UNAUTHENTICATED
    assert otro_servicio.value.code() is grpc.StatusCode.PERMISSION_DENIED
    errores = {dict(k)["error.type"]: n for k, n in nuevas().items()}
    assert errores == {"UNAUTHENTICATED": 1, "PERMISSION_DENIED": 1}  # la alerta de autenticación entre servicios


# ── La cola ──
async def test_la_cola_continua_la_traza_del_relay_y_la_pasa_a_la_respuesta(vhost, almacen, telemetria, nuevas, caplog):  # noqa: F811
    caplog.set_level(logging.INFO)  # el «Trabajo … maquetado» es INFO
    trabajo, cuerpo = encargo(almacen)
    m = mensaje(cuerpo, trabajo)
    m.headers["traceparent"] = TRACEPARENT  # como lo pone el relay de Django: el de su span de publicación
    c = consumidor(ajustes(vhost, almacen))
    await c.conectar()
    parar = asyncio.Event()
    tarea = asyncio.create_task(c.escuchar(parar))
    await publicar_encargo(vhost, m)
    respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas")
    parar.set()
    await tarea
    await c.cerrar()

    spans = {s.name: s for s in de_la_traza(telemetria)}
    proceso, publicacion = spans["process maquetador.encargos"], spans["publish gastos.informes.respuestas"]
    assert f"{proceso.parent.span_id:016x}" == PADRE and proceso.attributes["gastos.resultado"] == "maquetado"
    assert publicacion.parent.span_id == proceso.context.span_id
    assert respuesta.headers["traceparent"] == f"00-{TRAZA}-{publicacion.context.span_id:016x}-01"
    [log] = [r for r in telemetria.logs() if "maquetado" in str(r.body)]
    assert log.attributes["trabajo_id"] == trabajo and f"{log.trace_id:032x}" == TRAZA
    assert nuevas() == {(("gastos.camino", "amqp"), ("gastos.operacion", m.type), ("resultado", "ok")): 1}
    [cliente] = nuevas("gastos.camino.cliente.duracion")
    assert ("gastos.destino", "gastos.informes.respuestas") in cliente and red.CLIENTE == "cliente"
