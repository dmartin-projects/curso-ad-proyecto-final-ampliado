"""Un servidor gRPC de verdad (en un puerto libre de este equipo) con el contrato del maquetador y el comportamiento
que pida cada test: fallar con un código las primeras N veces, tardar, devolver unos trozos… (módulo 118).

Es el lado servidor del MISMO código generado que usa el adapter: lo que se prueba es el adapter y la red (deadlines,
reintentos, códigos de estado), no el maquetador (que tiene sus propios tests, y uno de paridad: test_paridad.py)."""

import threading
import time
from concurrent import futures

import grpc

from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc


class MaquetadorDePrueba(pb_grpc.MaquetadorServiceServicer):
    def __init__(self):
        self.trozos = [b"%PDF-1.7 ", b"de prueba"]
        self.fallos: list[grpc.StatusCode] = []  # uno por llamada, hasta que se acaban
        self.tarda = 0.0
        self.peticiones: list[pb.MaquetarInformeRequest] = []
        self.deadlines: list[float | None] = []  # lo que le quedaba a cada una al llegar
        self.autorizaciones: list[str | None] = []  # la cabecera authorization de cada una
        self.exige: str | None = None  # si se pone, lo que tiene que traer authorization (si no, UNAUTHENTICATED)
        self._lock = threading.Lock()

    def MaquetarInforme(self, request, context):  # noqa: N802 — el nombre del RPC
        with self._lock:
            self.peticiones.append(request)
            self.deadlines.append(context.time_remaining())
            autorizacion = dict(context.invocation_metadata()).get("authorization")
            self.autorizaciones.append(autorizacion)
            fallo = self.fallos.pop(0) if self.fallos else None
        if self.exige is not None and autorizacion != self.exige:
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "de prueba: no es el secreto")
        if fallo is not None:
            context.abort(fallo, f"de prueba: {fallo.name}")
        time.sleep(self.tarda)
        for trozo in self.trozos:
            yield pb.MaquetarInformeResponse(trozo=trozo)


def arrancar() -> tuple[grpc.Server, MaquetadorDePrueba, str]:
    servidor = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    servicer = MaquetadorDePrueba()
    pb_grpc.add_MaquetadorServiceServicer_to_server(servicer, servidor)
    puerto = servidor.add_insecure_port("127.0.0.1:0")
    servidor.start()
    return servidor, servicer, f"127.0.0.1:{puerto}"
