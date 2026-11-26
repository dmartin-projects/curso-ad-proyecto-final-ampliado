# maquetador/infrastructure/security/certificado_de_cliente.py — QUIÉN se conecta: la identidad del certificado de
# cliente (módulo 120)
#
# El handshake de mTLS (tls.py) ya garantiza que el cliente tiene un certificado de NUESTRA CA, vigente y con su clave.
# Pero la CA firma los de todos los servicios: eso no dice que sea gastos-backend. Este interceptor lo mira en la
# conexión (el SAN, que gRPC da como peer_identities) y deja pasar solo a los de `permitidos`. Es la identidad de
# TRANSPORTE; el JWT (token_de_servicio.py) sigue siendo la de APLICACIÓN, con su audiencia y su scope. Hacen falta
# las dos: un contenedor de la red sin el certificado no conecta, y con un token robado pero otro certificado, tampoco.
#
# Sin certificado (solo por el puerto de la salud, en loopback y sin TLS) se responde UNAUTHENTICATED; con el de otro
# servicio, PERMISSION_DENIED. La salud queda libre en los dos puertos.
#
# El contexto de la conexión solo existe dentro del handler, así que el interceptor envuelve el del método: la
# comprobación va antes que todo lo demás, también antes que la respuesta del interceptor del token.
import logging
from collections.abc import Callable

import grpc

from maquetador.infrastructure.security.token_de_servicio import LIBRES

logger = logging.getLogger(__name__)


class CertificadoDeCliente(grpc.aio.ServerInterceptor):
    def __init__(self, permitidos: frozenset[str]):
        self.permitidos = permitidos

    async def intercept_service(self, continuation, details: grpc.HandlerCallDetails):
        handler = await continuation(details)
        if handler is None or details.method in LIBRES:
            return handler
        return _envolver(handler, lambda context: self._comprobar(context, details.method))

    def _comprobar(self, context: grpc.aio.ServicerContext, metodo: str) -> tuple[grpc.StatusCode, str] | None:
        identidades = {i.decode() for i in (context.peer_identities() or ())}
        if not identidades:
            return grpc.StatusCode.UNAUTHENTICATED, "Falta el certificado de cliente"
        if identidades.isdisjoint(self.permitidos):
            logger.warning("Certificado de %s en %s: no es un cliente permitido", sorted(identidades), metodo)
            return grpc.StatusCode.PERMISSION_DENIED, "El certificado no es de un cliente permitido"
        return None


def _envolver(handler: grpc.RpcMethodHandler, comprobar: Callable) -> grpc.RpcMethodHandler:
    """El mismo handler (mismo tipo y serialización), con `comprobar(context)` antes de la llamada. El de dentro
    puede devolver una respuesta, un iterador asíncrono (stream) o nada (el que solo aborta, del token)."""

    async def unario(peticion, context):
        if fallo := comprobar(context):
            await context.abort(*fallo)
        return await _de(handler)(peticion, context)

    async def flujo(peticion, context):
        if fallo := comprobar(context):
            await context.abort(*fallo)
        resultado = _de(handler)(peticion, context)
        if hasattr(resultado, "__aiter__"):
            async for respuesta in resultado:
                yield respuesta
        else:
            await resultado

    serializacion = {
        "request_deserializer": handler.request_deserializer,
        "response_serializer": handler.response_serializer,
    }
    if handler.request_streaming and handler.response_streaming:
        return grpc.stream_stream_rpc_method_handler(flujo, **serializacion)
    if handler.request_streaming:
        return grpc.stream_unary_rpc_method_handler(unario, **serializacion)
    if handler.response_streaming:
        return grpc.unary_stream_rpc_method_handler(flujo, **serializacion)
    return grpc.unary_unary_rpc_method_handler(unario, **serializacion)


def _de(handler: grpc.RpcMethodHandler):
    return handler.stream_stream or handler.stream_unary or handler.unary_stream or handler.unary_unary
