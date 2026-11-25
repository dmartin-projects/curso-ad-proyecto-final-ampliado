# informes/infrastructure/grpc/maquetador_grpc.py — IMaquetador por gRPC: el servicio maquetador (módulo 118)
#
# Otro adapter del MISMO port que MaquetadorWeasyPrint: el use case no cambia (strangler fig: INFORMES_MAQUETADOR elige
# uno u otro). Lo que añade una llamada por la red, y que el local no necesitaba:
# - un deadline en cada llamada (viaja al servidor, que no empieza si no le llega);
# - reintentos de lo que no llegó a empezar (UNAVAILABLE), en la configuración del canal (retryPolicy);
# - un circuit breaker por destino (el de core, en Redis: lo comparten web y workers), que deja de llamar a un
#   maquetador caído en vez de esperar su deadline en cada petición;
# - y los fallos traducidos a MaquetadorNoDisponibleException, que el resto de Django entiende.
#
# Quién llama (módulo 119): `authorization: Bearer <JWT de servicio>` en cada llamada (autorizacion.py). El token es de
# gastos-backend para la audiencia del maquetador, con el scope maquetador:maquetar (ITokenDeServicio, de core: caché y
# renovación). Si el maquetador lo rechaza (UNAUTHENTICATED: caducado, de una clave que ya no se publica…), se tira y
# se repite UNA vez con uno nuevo. Sin TLS, el token va en claro por la red interna hasta el mTLS del 120.
import json
import logging
import os
import threading
import time

import grpc

from core.application.ports.i_token_de_servicio import ITokenDeServicio
from core.domain.exceptions.token_de_servicio_no_disponible_exception import TokenDeServicioNoDisponibleException
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.cache.circuito_abierto_exception import CircuitoAbiertoException
from informes.application.ports.i_maquetador import IMaquetador
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.domain.read_models.datos_del_informe import DatosDelInforme
from informes.infrastructure.grpc.autorizacion import Autorizacion
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from informes.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2_grpc as pb_grpc
from informes.infrastructure.grpc.mensajes import a_peticion

logger = logging.getLogger(__name__)
SERVICIO = pb.DESCRIPTOR.services_by_name["MaquetadorService"].full_name  # gastos.maquetador.v1.MaquetadorService

# La service config del canal (gRFC A6). Solo se reintenta UNAVAILABLE: la llamada no llegó a empezar (no hay servidor,
# o estaba parando), así que repetirla es seguro. DEADLINE_EXCEEDED no: el tiempo ya se ha gastado. RESOURCE_EXHAUSTED
# tampoco: el servidor dice que está lleno, e insistir es justo lo que no hay que hacer. Una llamada se da por
# «comprometida» en cuanto llegan las cabeceras o el primer trozo de la respuesta: a partir de ahí ya no se repite. Y
# los reintentos caben dentro del deadline: no lo alargan.
CONFIGURACION = {
    "methodConfig": [
        {
            "name": [{"service": SERVICIO}],
            "retryPolicy": {
                "maxAttempts": 3,
                "initialBackoff": "0.1s",
                "maxBackoff": "1s",
                "backoffMultiplier": 2,  # 0,1 s y 0,2 s, con jitter (gRPC espera un tiempo al azar hasta ese máximo)
                "retryableStatusCodes": ["UNAVAILABLE"],
            },
        }
    ]
}
TRANSITORIOS = {grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.RESOURCE_EXHAUSTED}
SCOPES = frozenset({"maquetador:maquetar"})


class Canales:
    """Un canal por destino y POR PROCESO, creado al primer uso.

    gRPC no admite fork (doc/fork_support.md): un canal abierto en un proceso no vale en sus hijos, y Celery prefork y
    gunicorn crean los suyos con fork. Por eso nada de canales al importar: cada worker crea el suyo después del fork,
    y si el proceso cambia (os.getpid()), los heredados se olvidan sin tocarlos (ni close(): son del padre)."""

    def __init__(self):
        self._pid, self._canales, self._lock = None, {}, threading.Lock()

    def stub(self, destino: str, cabecera) -> pb_grpc.MaquetadorServiceStub:
        """El stub sobre el canal de este proceso, con `cabecera` en cada llamada. Lo caro (el canal: la conexión
        HTTP/2) se guarda por destino; envolverlo con el interceptor de la cabecera no cuesta nada, y así cada adapter
        manda la suya (también en los reintentos de la retryPolicy, que repite la llamada ya con su metadata)."""
        with self._lock:
            if self._pid != os.getpid():
                self._pid, self._canales = os.getpid(), {}
            if destino not in self._canales:
                self._canales[destino] = grpc.insecure_channel(
                    destino,
                    options=[("grpc.service_config", json.dumps(CONFIGURACION)), ("grpc.enable_retries", 1)],
                )
            canal = self._canales[destino]
        return pb_grpc.MaquetadorServiceStub(grpc.intercept_channel(canal, Autorizacion(cabecera)))


canales = Canales()  # el objeto sí al importar: vacío, no abre nada


class MaquetadorGrpc(IMaquetador):
    def __init__(
        self,
        destino: str,
        *,
        timeout: float,
        circuito: CircuitBreaker,
        tokens: ITokenDeServicio,
        audiencia: str,
        zona_horaria: str = "",
    ):
        self.destino, self.timeout, self.circuito = destino, timeout, circuito
        self.tokens, self.audiencia = tokens, audiencia  # el token, nunca en un log ni en una excepción
        self.zona_horaria = zona_horaria  # ejercicio 2: la del «Generado el …» (TIME_ZONE, como el local)

    def pdf(self, datos: DatosDelInforme, idioma: str | None = None) -> bytes:
        peticion = a_peticion(datos, idioma, self.zona_horaria)
        try:
            return self.circuito.llamar(self._maquetar, peticion)
        except CircuitoAbiertoException as e:  # falló hace poco: ni se intenta (ni se espera su deadline)
            raise MaquetadorNoDisponibleException(f"{self.destino}: circuito abierto") from e

    def _maquetar(self, peticion: pb.MaquetarInformeRequest) -> bytes:
        limite = time.monotonic() + self.timeout  # el deadline de todo: también el intento con el token nuevo
        for intento in (1, 2):
            token = self._token()
            try:
                # timeout: el deadline de la llamada entera, reintentos incluidos. Los trozos se juntan según llegan
                stub = canales.stub(self.destino, lambda token=token: f"Bearer {token}")
                trozos = stub.MaquetarInforme(peticion, timeout=max(0.0, limite - time.monotonic()))
                return b"".join(t.trozo for t in trozos)
            except grpc.RpcError as e:
                if e.code() is grpc.StatusCode.UNAUTHENTICATED and intento == 1:
                    self.tokens.descartar(self.audiencia, SCOPES, token)  # ya no vale: otro, una vez
                    continue
                if e.code() not in TRANSITORIOS:
                    # INVALID_ARGUMENT, UNAUTHENTICATED dos veces (otro emisor u otra audiencia en los dos lados),
                    # PERMISSION_DENIED (falta el scope), INTERNAL…: un error de configuración o de código, no de
                    # disponibilidad. Ni se reintenta ni abre el circuito: un 500
                    raise
                logger.warning("Maquetador %s: %s (%s)", self.destino, e.code().name, e.details())
                raise MaquetadorNoDisponibleException(f"{self.destino}: {e.code().name}") from e
        raise AssertionError("inalcanzable")  # pragma: no cover

    def _token(self) -> str:
        try:
            return self.tokens.token(self.audiencia, SCOPES)
        except TokenDeServicioNoDisponibleException as e:  # sin token no se puede llamar: como si no estuviera
            raise MaquetadorNoDisponibleException(f"{self.destino}: sin token de servicio") from e
