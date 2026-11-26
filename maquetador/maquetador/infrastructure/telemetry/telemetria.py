# maquetador/infrastructure/telemetry/telemetria.py — OpenTelemetry del servicio (módulo 118, como el de estadísticas
# del 89). Apagado salvo con OTEL_ENABLED=true.
#
# Las mismas variables estándar (OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT…) y el mismo collector que Django: el
# interceptor de gRPC lee el traceparent de la metadata, y la vista previa y su maquetación salen en la misma traza.
# Y métricas (módulo 120): las de caducidad de su certificado (caducidad.py). Desde el 124, las RED (red.py) y los logs
# por OTLP, con el trace_id (a Loki, como los de Django).
import logging
import os

from opentelemetry import trace

from maquetador.infrastructure.telemetry.registro import ConTrabajo

logger = logging.getLogger(__name__)
_configurado = False


def activo() -> bool:
    return os.environ.get("OTEL_ENABLED", "").lower() in {"1", "true", "yes"}


def configurar(servicio: str, *, exportador=None, lector=None, exportador_logs=None) -> bool:
    """Trazas, métricas y logs por OTLP. `exportador` (trazas), `lector` (métricas) y `exportador_logs`, solo para
    tests (en memoria)."""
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
    _logs_por_otlp(proveedor.resource, exportador_logs, en_pruebas=exportador is not None)
    _configurado = True
    logger.info("OpenTelemetry activo")
    return True


def interceptores() -> list:
    """Los server interceptors de gRPC: un span por llamada, que continúa la traza de quien llama."""
    if not _configurado:
        return []
    from opentelemetry.instrumentation.grpc import aio_server_interceptor

    return [aio_server_interceptor()]


def _logs_por_otlp(recurso, exportador_logs, *, en_pruebas: bool) -> None:
    """Módulo 124: los logging.* del servicio también por OTLP (a Loki, como los de Django), con el trace_id y el
    span_id de su span: en Grafana, de una traza a sus logs en los tres servicios. Los del propio SDK, no (con el
    collector caído, cada aviso sería otro envío fallido). En los tests, solo con un exportador en memoria."""
    if en_pruebas and exportador_logs is None:
        return
    from opentelemetry._logs import set_logger_provider
    from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, SimpleLogRecordProcessor

    logs = LoggerProvider(resource=recurso)
    if exportador_logs is not None:
        logs.add_log_record_processor(SimpleLogRecordProcessor(exportador_logs))
    else:
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter

        logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logs)
    manejador = LoggingHandler(level=logging.INFO, logger_provider=logs)
    manejador.addFilter(lambda registro: not registro.name.startswith("opentelemetry"))
    manejador.addFilter(ConTrabajo())  # el trabajo_id, como atributo del log
    logging.getLogger().addHandler(manejador)
