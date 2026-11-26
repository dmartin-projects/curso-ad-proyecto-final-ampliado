"""Ejercicio 3 del módulo 118: load shedding, medido.

    uv run python -m scripts.medir_carga --concurrentes 2      # con load shedding
    uv run python -m scripts.medir_carga --concurrentes 1000   # sin él (todas entran y esperan su turno)

Arranca el servidor de verdad (en un puerto libre, con el pool de procesos y WeasyPrint) y le manda `--llamadas` a la
vez, cada una con su deadline. Cuenta qué código recibe cada una y cuánto tarda, y cuántos PDF llegó a hacer el
servidor: un PDF terminado cuando su llamada ya ha vencido es CPU tirada. Con mTLS (módulo 120), como en producción:
una CA de usar y tirar (infra/ca/crear.py) en un directorio temporal.
"""

import argparse
import asyncio
import importlib.util
import statistics
import sys
import tempfile
import threading
import time
from collections import defaultdict
from pathlib import Path

import grpc
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from grpc_health.v1 import health_pb2

from maquetador.ajustes import Ajustes
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.infrastructure.clock.reloj_sistema import RelojSistema
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from maquetador.infrastructure.grpc.servidor import crear_servidor, marcar
from maquetador.infrastructure.pdf.generador_en_procesos import GeneradorEnProcesos
from maquetador.infrastructure.security.validador_de_tokens import ValidadorDeTokens

# El servidor es de este script: un emisor de mentira con su clave, y un token suyo (módulo 119)
EMISOR, AUDIENCIA = "http://medir-carga", "https://maquetador.gastos.internal"
_CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_CLAIMS = {"iss": EMISOR, "sub": "medir", "client_id": "medir", "aud": AUDIENCIA, "scope": "maquetador:maquetar"}
_CLAIMS |= {"iat": int(time.time()), "exp": int(time.time()) + 3600, "jti": "medir-carga"}
AUTORIZADO = (("authorization", "Bearer " + jwt.encode(_CLAIMS, _CLAVE, "RS256", headers={"typ": "at+jwt"})),)


def _pki(directorio: Path) -> grpc.ChannelCredentials:
    """El certificado del servidor en `directorio`/maquetador y las credenciales del cliente (gastos-backend)."""
    ruta = Path(__file__).resolve().parents[2] / "infra" / "ca" / "crear.py"
    spec = importlib.util.spec_from_file_location("infra_ca_crear", ruta)
    ca = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ca)
    autoridad = ca.crear_ca("Gastos CA (medir carga)")
    confianza = ca.pem_certificado(autoridad.certificado)
    ca.guardar([ca.emitir(autoridad, ca.SERVICIOS["maquetador"], desarrollo=True)], confianza, directorio)
    cliente = ca.emitir(autoridad, ca.SERVICIOS["gastos-backend"])
    return grpc.ssl_channel_credentials(confianza, ca.pem_clave(cliente.clave), ca.pem_certificado(cliente.certificado))


class SuClave:
    """Las «claves del emisor» del script: la pública de su clave, sin JWKS."""

    def clave(self, _token):
        return _CLAVE.public_key()


PETICION = pb.MaquetarInformeRequest(
    datos=pb.DatosDelInforme(
        hogar="Casa",
        resumen=pb.ResumenDelInforme(
            mes=pb.Fecha(anio=2026, mes=10, dia=1),
            gastos=pb.Decimal(valor="20.00"),
            ingresos=pb.Decimal(valor="0"),
            balance=pb.Decimal(valor="-20.00"),
        ),
        movimientos=[  # unas páginas: un PDF de unos cientos de ms
            pb.MovimientoDelInforme(
                fecha=pb.Fecha(anio=2026, mes=10, dia=1 + i % 28),
                concepto=f"Compra {i}",
                cuenta="Común",
                importe=pb.Decimal(valor="-1.00"),
                categoria=f"Categoría {i % 10}",
            )
            for i in range(100)
        ],
    )
)


class Contador(GeneradorEnProcesos):
    """El generador del servidor, contando los PDF que termina (los entregue o no)."""

    def __init__(self, procesos):
        super().__init__(procesos)
        self.hechos, self._lock = 0, threading.Lock()

    def pdf(self, *args):
        contenido = super().pdf(*args)
        with self._lock:
            self.hechos += 1
        return contenido


async def una(stub, deadline) -> tuple[str, float]:
    inicio = time.monotonic()
    try:
        async for _ in stub.MaquetarInforme(PETICION, timeout=deadline, metadata=AUTORIZADO):
            pass
        codigo = "OK"
    except grpc.aio.AioRpcError as e:
        codigo = e.code().name
    return codigo, time.monotonic() - inicio


async def medir(a: argparse.Namespace, tls: Path) -> None:
    credenciales = _pki(tls)
    generador = Contador(a.procesos)
    generador.calentar()
    ajustes = Ajustes(
        _env_file=None,
        direccion="127.0.0.1:0",
        direccion_salud="127.0.0.1:0",
        tls_dir=tls / "maquetador",
        concurrentes=a.concurrentes,
        procesos=a.procesos,
        emisor=EMISOR,
        jwks_url="http://medir-carga/jwks",  # no se pide: SuClave
    )
    servidor, salud, puertos = crear_servidor(
        ajustes,
        lambda: MaquetarInformeUseCase(generador=generador, reloj=RelojSistema(ajustes.zona_horaria)),
        ValidadorDeTokens(SuClave(), emisor=EMISOR, audiencia=AUDIENCIA),
    )
    await servidor.start()
    await marcar(salud, health_pb2.HealthCheckResponse.SERVING)
    async with grpc.aio.secure_channel(f"localhost:{puertos.servicio}", credenciales) as canal:
        stub = pb_grpc.MaquetadorServiceStub(canal)
        _, solo = await una(stub, 30)  # lo que tarda uno, sin nadie más
        generador.hechos = 0
        inicio = time.monotonic()
        resultados = await asyncio.gather(*(una(stub, a.deadline) for _ in range(a.llamadas)))
        total = time.monotonic() - inicio
        await asyncio.sleep(a.deadline)  # lo que el servidor sigue maquetando cuando ya nadie espera
    await servidor.stop(None)
    generador.cerrar()

    por_codigo = defaultdict(list)
    for codigo, segundos in resultados:
        por_codigo[codigo].append(segundos)
    print(
        f"concurrentes={a.concurrentes} procesos={a.procesos} llamadas={a.llamadas} deadline={a.deadline:g} s "
        f"(un PDF solo: {solo:.2f} s; todas: {total:.2f} s)"
    )
    for codigo, tiempos in sorted(por_codigo.items()):
        p95 = statistics.quantiles(tiempos, n=20, method="inclusive")[-1] if len(tiempos) > 1 else tiempos[0]
        print(f"  {codigo:<20} {len(tiempos):>3}   mediana {statistics.median(tiempos):5.2f} s   p95 {p95:5.2f} s")
    hechos, entregados = generador.hechos, len(por_codigo["OK"])
    print(f"  PDF hechos por el servidor: {hechos} (entregados: {entregados}; tirados: {hechos - entregados})")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--concurrentes", type=int, default=2)
    p.add_argument("--procesos", type=int, default=2)
    p.add_argument("--llamadas", type=int, default=20)
    p.add_argument("--deadline", type=float, default=3.0)
    with tempfile.TemporaryDirectory() as tls:
        asyncio.run(medir(p.parse_args(), Path(tls)))
