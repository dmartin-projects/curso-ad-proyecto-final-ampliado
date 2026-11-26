# informes/infrastructure/grpc/credenciales.py — con qué se presenta Django al maquetador (módulos 119 y 120)
#
# Dos credenciales, una por capa, como las combina gRPC:
# - las del CANAL (la conexión): TLS con el certificado de cliente de gastos-backend, y el del maquetador comprobado con
#   NUESTRAS CA (y su nombre, el del destino: «maquetador»). Es mTLS: los dos lados se identifican en el handshake;
# - las de la LLAMADA: `authorization: Bearer <JWT de servicio>` en la metadata de cada una (también de cada reintento
#   de la retryPolicy), con grpc.metadata_call_credentials.
# gRPC solo manda call credentials por un canal seguro: por uno sin TLS, la llamada ni sale (UNAUTHENTICATED
# «Established channel does not have a sufficient security level to transfer call credential»). Así, el token no puede
# viajar en claro aunque alguien configure mal el canal.
from collections.abc import Callable

import grpc

from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio


def del_canal(tls: TlsDeServicio) -> grpc.ChannelCredentials:
    ca, certificado, clave = tls.pem()
    return grpc.ssl_channel_credentials(root_certificates=ca, private_key=clave, certificate_chain=certificado)


class _TokenDeServicio(grpc.AuthMetadataPlugin):
    def __init__(self, cabecera: Callable[[], str]):
        self.cabecera = cabecera

    def __call__(self, context: grpc.AuthMetadataContext, callback: grpc.AuthMetadataPluginCallback) -> None:
        callback((("authorization", self.cabecera()),), None)


def de_la_llamada(cabecera: Callable[[], str]) -> grpc.CallCredentials:
    """`cabecera()`: "Bearer <JWT>". Una función, para que cada llamada (y cada adapter) mande la suya."""
    return grpc.metadata_call_credentials(_TokenDeServicio(cabecera), name="token-de-servicio")
