# maquetador/infrastructure/security/token_de_servicio.py — quién puede llamar al maquetador: un JWT de servicio
# (RFC 9068) del authorization server de Gastos (módulo 119)
#
# Un server interceptor: antes de cada llamada, la metadata tiene que traer `authorization: Bearer <JWT>`, y el JWT se
# comprueba EN LOCAL, con la clave pública del JWKS del servidor (sin preguntarle nada en cada llamada):
# typ at+jwt, algoritmo de una lista blanca, iss, aud y exp (validador_de_tokens.py), y el scope del método
# (maquetador:maquetar): sin él, PERMISSION_DENIED.
# Un token que no vale es UNAUTHENTICATED (y el servicer ni se entera); no poder comprobarlo (el JWKS no se puede
# descargar y no hay claves conocidas), UNAVAILABLE. La salud (grpc.health.v1) queda libre: la consulta Docker.
#
# A diferencia de un secreto compartido, caduca en 5 minutos, solo vale para este servicio y dice quién llama
# (client_id, a los logs). Viaja dentro del mTLS (módulo 120), que además identifica la conexión
# (certificado_de_cliente.py): las dos capas.
import asyncio
import logging

import grpc
import jwt

from maquetador.infrastructure.security.validador_de_tokens import TokenNoValido, ValidadorDeTokens

LIBRES = frozenset({"/grpc.health.v1.Health/Check", "/grpc.health.v1.Health/Watch"})
# El scope que pide cada método. Los que no están (reflection, solo en desarrollo) piden un token válido, sin scope
SCOPES = {"/gastos.maquetador.v1.MaquetadorService/MaquetarInforme": "maquetador:maquetar"}

logger = logging.getLogger(__name__)


class TokenDeServicio(grpc.aio.ServerInterceptor):
    def __init__(self, validador: ValidadorDeTokens, scopes: dict[str, str] = SCOPES):
        self.validador, self.scopes = validador, scopes

    async def intercept_service(self, continuation, details: grpc.HandlerCallDetails):
        if details.method in LIBRES:
            return await continuation(details)
        esquema, _, token = dict(details.invocation_metadata or ()).get("authorization", "").partition(" ")
        if esquema.lower() != "bearer" or not token:  # RFC 6750 §2.1: el esquema no distingue mayúsculas
            return _rechazar(await continuation(details), grpc.StatusCode.UNAUTHENTICATED, "Falta el token de servicio")
        try:
            # La primera vez (o con un kid nuevo) descarga el JWKS: es red, fuera del event loop
            llamante = await asyncio.to_thread(self.validador.validar, token)
        except TokenNoValido as e:
            logger.info("Token rechazado en %s: %s", details.method, e.motivo)
            return _rechazar(
                await continuation(details), grpc.StatusCode.UNAUTHENTICATED, "El token de servicio no vale"
            )
        except jwt.PyJWKClientConnectionError:
            logger.warning("Sin el JWKS del emisor: no se puede comprobar ningún token")
            mensaje = "No se pueden comprobar las credenciales ahora"
            return _rechazar(await continuation(details), grpc.StatusCode.UNAVAILABLE, mensaje)
        requerido = self.scopes.get(details.method)
        if requerido is not None and requerido not in llamante.scopes:
            logger.info("%s sin el scope %s en %s", llamante.client_id, requerido, details.method)
            return _rechazar(
                await continuation(details), grpc.StatusCode.PERMISSION_DENIED, f"Falta el scope {requerido}"
            )
        logger.debug("%s llama a %s (jti %s)", llamante.client_id, details.method, llamante.jti)
        return await continuation(details)


def _rechazar(handler: grpc.RpcMethodHandler | None, codigo: grpc.StatusCode, mensaje: str):
    """Un handler del mismo tipo (unary o stream) que el del método, que solo responde `codigo`."""
    if handler is None:  # un método que no existe: UNIMPLEMENTED, como sin interceptor
        return None

    async def abortar(_peticion, context: grpc.aio.ServicerContext):
        await context.abort(codigo, mensaje)

    serializacion = {
        "request_deserializer": handler.request_deserializer,
        "response_serializer": handler.response_serializer,
    }
    if handler.request_streaming and handler.response_streaming:
        return grpc.stream_stream_rpc_method_handler(abortar, **serializacion)
    if handler.request_streaming:
        return grpc.stream_unary_rpc_method_handler(abortar, **serializacion)
    if handler.response_streaming:
        return grpc.unary_stream_rpc_method_handler(abortar, **serializacion)
    return grpc.unary_unary_rpc_method_handler(abortar, **serializacion)
