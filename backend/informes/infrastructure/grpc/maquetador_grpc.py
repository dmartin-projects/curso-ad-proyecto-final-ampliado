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
# Quién llama: `authorization: Bearer <MAQUETADOR_SECRETO>` en cada llamada (autorizacion.py). Un secreto compartido y,
# sin TLS, en claro por la red interna: en este módulo el maquetador solo existe en desarrollo (prod.py no deja usarlo).
# En el 119 la cabecera lleva un JWT de servicio, y en el 120 el canal va con mTLS.
import json
import logging
import os
import threading

import grpc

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
    def __init__(self, destino: str, *, timeout: float, circuito: CircuitBreaker, secreto: str, zona_horaria: str = ""):
        self.destino, self.timeout, self.circuito = destino, timeout, circuito
        self._secreto = secreto  # nunca en un log ni en una excepción
        self.zona_horaria = zona_horaria  # ejercicio 2: la del «Generado el …» (TIME_ZONE, como el local)

    def _cabecera(self) -> str:
        return f"Bearer {self._secreto}"

    def pdf(self, datos: DatosDelInforme, idioma: str | None = None) -> bytes:
        peticion = a_peticion(datos, idioma, self.zona_horaria)
        try:
            return self.circuito.llamar(self._maquetar, peticion)
        except CircuitoAbiertoException as e:  # falló hace poco: ni se intenta (ni se espera su deadline)
            raise MaquetadorNoDisponibleException(f"{self.destino}: circuito abierto") from e

    def _maquetar(self, peticion: pb.MaquetarInformeRequest) -> bytes:
        try:
            # timeout: el deadline de la llamada entera, reintentos incluidos. Los trozos se juntan según llegan
            trozos = canales.stub(self.destino, self._cabecera).MaquetarInforme(peticion, timeout=self.timeout)
            return b"".join(t.trozo for t in trozos)
        except grpc.RpcError as e:
            if e.code() not in TRANSITORIOS:
                # INVALID_ARGUMENT, UNAUTHENTICATED (el secreto de los dos lados no coincide), INTERNAL…: un error de
                # configuración o de código, no de disponibilidad. Ni se reintenta ni abre el circuito: un 500
                raise
            logger.warning("Maquetador %s: %s (%s)", self.destino, e.code().name, e.details())
            raise MaquetadorNoDisponibleException(f"{self.destino}: {e.code().name}") from e
