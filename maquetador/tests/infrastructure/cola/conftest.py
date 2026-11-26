"""Los encargos contra el RabbitMQ de desarrollo (módulo 122): cada test en su vhost, con la topología y los permisos de
/servicios (infra/rabbitmq/pruebas.py) y los usuarios del catálogo. Sin broker, se saltan; con RABBITMQ_EXIGIR=1 (el
CI), fallan."""

import asyncio
import importlib.util
import json
import threading
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import aio_pika
import pytest
from google.protobuf import json_format

from maquetador.ajustes import Ajustes
from maquetador.application.atender_encargo_use_case.atender_encargo_use_case import AtenderEncargoUseCase
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.infrastructure.cola import mensajes
from maquetador.infrastructure.cola.consumidor import ConsumidorDeEncargos, contexto_tls
from maquetador.infrastructure.entrega.subida_por_http import SubidaPorHttp
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.conftest import GENERADO
from tests.infrastructure.grpc.peticion import peticion

RAIZ = Path(__file__).resolve().parents[4]
_spec = importlib.util.spec_from_file_location("pruebas_rabbitmq", RAIZ / "infra" / "rabbitmq" / "pruebas.py")
rmq = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rmq)
PDF = b"%PDF-1.7 un informe"


def exigir_broker() -> None:
    """Sin broker, el test se salta; con RABBITMQ_EXIGIR=1 (el CI), falla."""
    if (motivo := rmq.disponible()) is not None:
        if rmq.exigido():
            pytest.fail(f"RABBITMQ_EXIGIR=1 y {motivo}")
        pytest.skip(motivo)


@pytest.fixture
def vhost():
    exigir_broker()
    v = rmq.crear_vhost("/pruebas-maquetador")
    yield v
    rmq.borrar_vhost(v)


async def conectar(usuario: str, vhost: str, *, contrasena: str | None = None, **kwargs):
    return await aio_pika.connect(
        host=rmq.HOST,
        port=rmq.PUERTO,
        login=usuario,
        password=rmq.contrasenas()[usuario] if contrasena is None else contrasena,
        virtualhost=vhost,
        ssl=True,
        ssl_context=kwargs.pop("ssl_context", contexto_tls(rmq.CA)),
        **kwargs,
    )


class Almacen:
    """El S3 de Django, en pequeño: acepta PUT en /bucket/… y guarda lo subido. `fallos`: respuestas antes de un 200."""

    def __init__(self):
        self.objetos, self.fallos, self.peticiones = {}, [], 0
        almacen = self

        class Manejador(BaseHTTPRequestHandler):
            def do_PUT(self):  # noqa: N802
                almacen.peticiones += 1
                cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
                codigo = almacen.fallos.pop(0) if almacen.fallos else 200
                if codigo == 200:
                    almacen.objetos[self.path.split("?")[0]] = (cuerpo, self.headers["Content-Type"])
                self.send_response(codigo)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.servidor.server_port}/gastos/informes/"


@pytest.fixture
def almacen():
    a = Almacen()
    yield a
    a.servidor.shutdown()


def ajustes(vhost: str, almacen: Almacen, **cambios) -> Ajustes:
    base = {
        "emisor": "http://localhost:8000/api/oauth",
        "jwks_url": "http://localhost:8000/jwks.json",
        "tls_dir": RAIZ / "infra" / "local" / "ca" / "maquetador",  # la CA de desarrollo: la del broker
        "rabbitmq_host": rmq.HOST,
        "rabbitmq_puerto": rmq.PUERTO,
        "rabbitmq_contrasena": rmq.contrasenas()["maquetador"],
        "rabbitmq_vhost": vhost,
        "entregas": (almacen.base,),
        "reintentos": ("5s",),
        "procesos": 2,
    }
    return Ajustes(_env_file=None, **(base | cambios))


def consumidor(a: Ajustes, generador: GeneradorFake | None = None, **kwargs) -> ConsumidorDeEncargos:
    generador = generador or GeneradorFake(PDF)
    caso = AtenderEncargoUseCase(
        maquetar=MaquetarInformeUseCase(generador=generador, reloj=RelojFake(GENERADO)),
        subida=SubidaPorHttp(a.entregas, timeout=5),
    )
    return ConsumidorDeEncargos(a, lambda: caso, **kwargs)


def encargo(almacen: Almacen, *, trabajo_id: str | None = None, url: str | None = None, color: str | None = None):
    trabajo_id = trabajo_id or str(uuid.uuid4())
    p = peticion(datos_de_octubre())
    if color:
        p.datos.resumen.por_categoria[0].color = color
    clave = f"informes/1/2026-10-{uuid.UUID(trabajo_id).hex}.pdf"
    m = pb.MaquetarInformeEncargo(
        trabajo_id=trabajo_id, peticion=p, entrega=pb.Entrega(url=url or f"{almacen.base}{clave}?firma=x", clave=clave)
    )
    m.generado_en.FromDatetime(GENERADO.astimezone(UTC))
    return trabajo_id, json.dumps(json_format.MessageToDict(m)).encode()


def mensaje(cuerpo: bytes, trabajo_id: str, *, usuario="gastos-comandos", caduca=None, **cambios) -> aio_pika.Message:
    caduca = caduca or datetime.now(UTC) + timedelta(minutes=10)
    propiedades = {
        "content_type": "application/json",
        "delivery_mode": aio_pika.DeliveryMode.PERSISTENT,
        "correlation_id": trabajo_id,
        "message_id": f"{trabajo_id}.1",
        "reply_to": "gastos.informes.respuestas",
        "type": mensajes.ENCARGO,
        "user_id": usuario,
        "headers": {"x-version-esquema": "1", "x-caduca": caduca.isoformat(), "x-intento": 1},
    } | cambios
    return aio_pika.Message(cuerpo, **propiedades)


async def publicar_encargo(vhost: str, m: aio_pika.Message, *, usuario="gastos-comandos") -> None:
    async with await conectar(usuario, vhost) as c:
        canal = await c.channel()
        x = await canal.get_exchange("maquetador.encargos", ensure=False)
        await x.publish(m, routing_key="maquetador.encargos")


async def esperar_mensaje(vhost: str, cola: str, *, usuario: str, segundos: float = 10):
    """El primer mensaje de `cola` (con ack), o None si no llega en `segundos`."""
    async with await conectar(usuario, vhost) as c:
        canal = await c.channel()
        q = await canal.get_queue(cola, ensure=False)
        for _ in range(int(segundos * 10)):
            m = await q.get(fail=False, no_ack=True)
            if m is not None:
                return m
            await asyncio.sleep(0.1)
    return None


async def contar(vhost: str, cola: str, *, usuario="maquetador") -> int:
    async with await conectar(usuario, vhost) as c:
        canal = await c.channel()
        return (await canal.declare_queue(cola, passive=True)).declaration_result.message_count
