# maquetador/infrastructure/security/secreto_compartido.py — quién puede llamar al maquetador (módulo 118)
#
# Un server interceptor: antes de cada llamada, la metadata tiene que traer `authorization: Bearer <secreto>`. Si falta
# o no coincide, UNAUTHENTICATED y el servicer ni se entera. La salud (grpc.health.v1) queda libre: la consultan el
# healthcheck de Docker y los balanceadores, y no dice nada que no se sepa.
#
# Es la primera capa, con sus límites dichos: un secreto compartido y estático (sin caducidad, igual para todos los que
# llaman) y, sin TLS, en claro por la red interna. El módulo 119 cambia QUÉ se comprueba aquí (un JWT de servicio, con
# su firma, `aud` y `scope`) y el 120 añade mTLS; el sitio y la forma (un interceptor) se quedan.
import hmac

import grpc

LIBRES = frozenset({"/grpc.health.v1.Health/Check", "/grpc.health.v1.Health/Watch"})


class SecretoCompartido(grpc.aio.ServerInterceptor):
    def __init__(self, secreto: str):
        self._esperado = f"Bearer {secreto}".encode()

    async def intercept_service(self, continuation, details: grpc.HandlerCallDetails):
        if details.method in LIBRES:
            return await continuation(details)
        cabecera = dict(details.invocation_metadata or ()).get("authorization", "")
        # compare_digest: el tiempo no depende de cuántos caracteres aciertan (un == sí, y deja adivinarlo por partes)
        if hmac.compare_digest(cabecera.encode(), self._esperado):
            return await continuation(details)
        return _rechazar(await continuation(details))


async def _abortar(_peticion, context: grpc.aio.ServicerContext):
    await context.abort(grpc.StatusCode.UNAUTHENTICATED, "Falta authorization: Bearer <secreto>, o no es el bueno")


def _rechazar(handler: grpc.RpcMethodHandler | None) -> grpc.RpcMethodHandler | None:
    """Un handler del mismo tipo (unary o stream) que el del método, que solo responde UNAUTHENTICATED."""
    if handler is None:  # un método que no existe: UNIMPLEMENTED, como sin interceptor
        return None
    serializacion = {
        "request_deserializer": handler.request_deserializer,
        "response_serializer": handler.response_serializer,
    }
    if handler.request_streaming and handler.response_streaming:
        return grpc.stream_stream_rpc_method_handler(_abortar, **serializacion)
    if handler.request_streaming:
        return grpc.stream_unary_rpc_method_handler(_abortar, **serializacion)
    if handler.response_streaming:
        return grpc.unary_stream_rpc_method_handler(_abortar, **serializacion)
    return grpc.unary_unary_rpc_method_handler(_abortar, **serializacion)
