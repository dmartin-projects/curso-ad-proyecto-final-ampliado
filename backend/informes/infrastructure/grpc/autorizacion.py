# informes/infrastructure/grpc/autorizacion.py — quién llama al maquetador: Django (módulo 118)
#
# Un client interceptor que añade `authorization: <cabecera()>` a la metadata de cada llamada. `cabecera` es una función
# y no un valor: hoy devuelve "Bearer <MAQUETADOR_SECRETO>"; en el módulo 119, un JWT de servicio que se renueva solo.
#
# 🔎 No es grpc.metadata_call_credentials, que sería lo idiomático: gRPC solo manda call credentials por un canal
# seguro, y por uno sin TLS la llamada falla con UNAUTHENTICATED «Established channel does not have a sufficient
# security level to transfer call credential» (comprobado con grpcio 1.85.4; con local_channel_credentials funciona,
# pero solo hacia 127.0.0.1, no de un contenedor a otro). Con el TLS del módulo 120, call credentials.
from collections import namedtuple
from collections.abc import Callable

import grpc


class _Detalles(
    namedtuple("_Detalles", ("method", "timeout", "metadata", "credentials", "wait_for_ready", "compression")),
    grpc.ClientCallDetails,
):
    """Los detalles de la llamada, con la metadata cambiada (grpc.ClientCallDetails no se puede copiar con otra)."""


class Autorizacion(grpc.UnaryStreamClientInterceptor):
    def __init__(self, cabecera: Callable[[], str]):
        self.cabecera = cabecera

    def intercept_unary_stream(self, continuation, detalles, peticion):
        metadata = [*(detalles.metadata or ()), ("authorization", self.cabecera())]
        return continuation(
            _Detalles(
                detalles.method,
                detalles.timeout,
                metadata,
                detalles.credentials,
                detalles.wait_for_ready,
                detalles.compression,
            ),
            peticion,
        )
