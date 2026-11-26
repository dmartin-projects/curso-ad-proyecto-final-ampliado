"""El servidor gRPC de verdad para los tests (módulos 118-120): `arrancar` y `maquetar`."""

import grpc
import pytest
from grpc_health.v1 import health_pb2

from maquetador.ajustes import Ajustes
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from maquetador.infrastructure.grpc.servidor import crear_servidor, marcar
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.conftest import AUTORIZADO, EMISOR, GENERADO, validador


@pytest.fixture
async def arrancar(pki):
    """await arrancar(generador, **ajustes) → un canal (con el certificado de gastos-backend) a un servidor nuevo, ya
    SERVING. `arrancar.conectar(cliente)`: otro canal al último, con otro cliente de la PKI de los tests (o `None`, sin
    TLS, al puerto de la salud). Al acabar, todo se cierra."""
    servidores, canales = [], []

    def conectar(cliente: str | None = "gastos-backend") -> grpc.aio.Channel:
        if cliente is None:
            canal = grpc.aio.insecure_channel(f"127.0.0.1:{_arrancar.puertos.salud}")
        else:  # localhost: el nombre de su certificado (SAN), que el cliente comprueba
            credenciales = pki.clientes[cliente].credenciales()
            canal = grpc.aio.secure_channel(f"localhost:{_arrancar.puertos.servicio}", credenciales)
        canales.append(canal)
        return canal

    async def _arrancar(generador, *, claves=None, **cambios):
        base = {"direccion": "127.0.0.1:0", "direccion_salud": "127.0.0.1:0", "tls_dir": pki.maquetador}
        base |= {"tiempo_minimo": 0.0, "emisor": EMISOR, "jwks_url": "http://as.test/jwks"}
        a = Ajustes(_env_file=None, **(base | cambios))
        caso_de_uso = MaquetarInformeUseCase(generador=generador, reloj=RelojFake(GENERADO))
        servidor, salud, _arrancar.puertos = crear_servidor(a, lambda: caso_de_uso, validador(claves))
        await servidor.start()
        await marcar(salud, health_pb2.HealthCheckResponse.SERVING)
        servidores.append(servidor)
        return conectar()

    _arrancar.conectar = conectar
    yield _arrancar
    for canal in canales:
        await canal.close()
    for servidor in servidores:
        await servidor.stop(None)


async def maquetar(canal, p, *, metadata=AUTORIZADO, **kwargs) -> tuple[bytes, int]:
    llamada = pb_grpc.MaquetadorServiceStub(canal).MaquetarInforme(p, metadata=metadata, **kwargs)
    trozos = [r.trozo async for r in llamada]
    return b"".join(trozos), len(trozos)
