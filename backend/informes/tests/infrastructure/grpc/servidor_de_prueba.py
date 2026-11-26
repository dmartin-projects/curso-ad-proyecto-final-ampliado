"""Un servidor gRPC de verdad (en un puerto libre de este equipo) con el contrato del maquetador y el comportamiento
que pida cada test: fallar con un código las primeras N veces, tardar, devolver unos trozos… (módulo 118). Con mTLS
(120), como el de verdad: su certificado (por defecto, el del maquetador de la PKI de los tests) y certificado de
cliente obligatorio de la CA de los tests; apunta quién se conectó.

Es el lado servidor del MISMO código generado que usa el adapter: lo que se prueba es el adapter y la red (deadlines,
reintentos, códigos de estado), no el maquetador (que tiene sus propios tests, y uno de paridad: test_paridad.py)."""

import threading
import time
from concurrent import futures
from pathlib import Path

import grpc

from core.tests import pki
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
        self.rechaza: set[str] = set()  # las cabeceras authorization que responde con UNAUTHENTICATED
        self.identidades: list[list[str]] = []  # las del certificado de cliente de cada una (el SAN)
        self.metadatos: list[dict] = []  # la metadata entera de cada una (módulo 124: el traceparent)
        self._lock = threading.Lock()

    def MaquetarInforme(self, request, context):  # noqa: N802 — el nombre del RPC
        with self._lock:
            self.peticiones.append(request)
            self.deadlines.append(context.time_remaining())
            self.metadatos.append(dict(context.invocation_metadata()))
            autorizacion = self.metadatos[-1].get("authorization")
            self.autorizaciones.append(autorizacion)
            self.identidades.append([i.decode() for i in context.peer_identities() or ()])
            fallo = self.fallos.pop(0) if self.fallos else None
        if autorizacion in self.rechaza:
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "de prueba: el token de servicio no vale")
        if fallo is not None:
            context.abort(fallo, f"de prueba: {fallo.name}")
        time.sleep(self.tarda)
        for trozo in self.trozos:
            yield pb.MaquetarInformeResponse(trozo=trozo)


def arrancar(tls: Path | None = None, *, sin_tls: bool = False) -> tuple[grpc.Server, MaquetadorDePrueba, str]:
    """El destino es localhost:<puerto>: el nombre del certificado del servidor. `tls`: otro directorio de servidor
    (uno de otra CA, caducado, de otro servicio…); `sin_tls`: un servidor sin TLS."""
    servidor = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    servicer = MaquetadorDePrueba()
    pb_grpc.add_MaquetadorServiceServicer_to_server(servicer, servidor)
    if sin_tls:
        puerto = servidor.add_insecure_port("127.0.0.1:0")
    else:
        d = tls or pki.directorio() / "maquetador"
        credenciales = grpc.ssl_server_credentials(
            [((d / "tls.key").read_bytes(), (d / "tls.crt").read_bytes())],
            root_certificates=(pki.directorio() / "ca" / "ca.crt").read_bytes(),
            require_client_auth=True,
        )
        puerto = servidor.add_secure_port("127.0.0.1:0", credenciales)
    servidor.start()
    return servidor, servicer, f"localhost:{puerto}"
