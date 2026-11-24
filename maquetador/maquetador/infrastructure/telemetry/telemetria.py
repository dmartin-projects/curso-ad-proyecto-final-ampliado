# maquetador/infrastructure/telemetry/telemetria.py — OpenTelemetry del servicio (módulo 118, como el de estadísticas
# del 89). Apagado salvo con OTEL_ENABLED=true.
#
# Las mismas variables estándar (OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT…) y el mismo collector que Django: el
# interceptor de gRPC lee el traceparent de la metadata, y la vista previa y su maquetación salen en la misma traza.
import logging
import os

from opentelemetry import trace

logger = logging.getLogger(__name__)
_configurado = False


def activo() -> bool:
    return os.environ.get("OTEL_ENABLED", "").lower() in {"1", "true", "yes"}


def configurar(servicio: str, *, exportador=None) -> bool:
    """Trazas por OTLP. `exportador` solo para tests (en memoria)."""
    global _configurado
    if _configurado:
        return True
    if not (activo() or exportador):
        return False
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

    proveedor = TracerProvider(resource=Resource.create({SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME", servicio)}))
    if exportador:
        proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    else:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        proveedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(proveedor)
    _configurado = True
    logger.info("OpenTelemetry activo")
    return True


def interceptores() -> list:
    """Los server interceptors de gRPC: un span por llamada, que continúa la traza de quien llama."""
    if not _configurado:
        return []
    from opentelemetry.instrumentation.grpc import aio_server_interceptor

    return [aio_server_interceptor()]
