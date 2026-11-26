# maquetador/infrastructure/grpc/metricas_red.py — el RED de las llamadas por gRPC, del lado del servidor (módulo 124)
#
# Un interceptor que envuelve el handler de cada método (como certificado_de_cliente.py: el estado final de la llamada
# solo se sabe dentro) y registra su duración con el código de gRPC en que acabó: OK, o el del abort (UNAUTHENTICATED
# del token, PERMISSION_DENIED del certificado, RESOURCE_EXHAUSTED del load shedding, DEADLINE_EXCEEDED…). Va el
# primero tras el de las trazas, así que también mide las llamadas que los de seguridad rechazan: un pico de
# UNAUTHENTICATED es una alerta (reglas.yaml). La salud no se mide: son las sondas de Docker.
import asyncio
import time

import grpc

from maquetador.infrastructure.security.token_de_servicio import LIBRES
from maquetador.infrastructure.telemetry import red


class MetricasRed(grpc.aio.ServerInterceptor):
    async def intercept_service(self, continuation, details: grpc.HandlerCallDetails):
        handler = await continuation(details)
        if handler is None or details.method in LIBRES:
            return handler
        return medido(handler, details.method.rsplit("/", 1)[-1])


def _codigo(context: grpc.aio.ServicerContext, error: BaseException | None) -> str:
    codigo = context.code()
    if codigo is not None and codigo is not grpc.StatusCode.OK:
        return codigo.name
    if error is None:
        return "OK"
    if isinstance(error, asyncio.CancelledError):  # el cliente colgó o venció su deadline a mitad
        return "CANCELLED"
    return "UNKNOWN"  # una excepción del servicer sin abort: gRPC la devuelve como UNKNOWN


def _registrar(metodo: str, inicio: float, context, error: BaseException | None) -> None:
    codigo = _codigo(context, error)
    red.registrar(
        red.SERVIDOR, red.GRPC, metodo, time.perf_counter() - inicio, error=None if codigo == "OK" else codigo
    )


def medido(handler: grpc.RpcMethodHandler, metodo: str) -> grpc.RpcMethodHandler:
    """El mismo handler (mismo tipo y serialización), medido de principio a fin (con todos los trozos del stream)."""
    de_dentro = handler.stream_stream or handler.stream_unary or handler.unary_stream or handler.unary_unary

    async def unario(peticion, context):
        inicio, error = time.perf_counter(), None
        try:
            return await de_dentro(peticion, context)
        except BaseException as e:
            error = e
            raise
        finally:
            _registrar(metodo, inicio, context, error)

    async def flujo(peticion, context):
        inicio, error = time.perf_counter(), None
        try:
            resultado = de_dentro(peticion, context)
            if hasattr(resultado, "__aiter__"):
                async for respuesta in resultado:
                    yield respuesta
            else:
                await resultado
        except BaseException as e:
            error = e
            raise
        finally:
            _registrar(metodo, inicio, context, error)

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
