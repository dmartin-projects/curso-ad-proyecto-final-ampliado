# maquetador/infrastructure/telemetry/telemetria.py — OpenTelemetry del servicio (módulo 118, como el de estadísticas
# del 89). Apagado salvo con OTEL_ENABLED=true.
#
# Las mismas variables estándar (OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT…) y el mismo collector que Django: el
# interceptor de gRPC lee el traceparent de la metadata, y la vista previa y su maquetación salen en la misma traza.
# Y métricas (módulo 120): las de caducidad de su certificado (caducidad.py).
import logging
import os

from opentelemetry import trace

logger = logging.getLogger(__name__)
_configurado = False


def activo() -> bool:
    return os.environ.get("OTEL_ENABLED", "").lower() in {"1", "true", "yes"}


def configurar(servicio: str, *, exportador=None, lector=None) -> bool:
    """Trazas y métricas por OTLP. `exportador` (trazas) y `lector` (métricas) solo para tests (en memoria)."""
    global _configurado
    if _configurado:
        return True
    if not (activo() or exportador):
        return False
    from opentelemetry import metrics
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

    recurso = Resource.create({SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME", servicio)})
    if lector is None and not exportador:
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter

        lector = PeriodicExportingMetricReader(OTLPMetricExporter())
    if lector is not None:
        metrics.set_meter_provider(MeterProvider(resource=recurso, metric_readers=[lector]))
    proveedor = TracerProvider(resource=recurso)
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
