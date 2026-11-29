# estadisticas/infrastructure/telemetry/telemetria.py — OpenTelemetry del servicio (módulo 85, sobre lo del 84;
# aquí desde el 89). Apagado salvo con OTEL_ENABLED=true.
#
# Mismas variables estándar que Django (OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT…) y el mismo collector: en
# Grafana, una petición a Django y su procesamiento aquí aparecen en la misma traza.
# Desde el 124, también las métricas RED (red.py) y los logs por OTLP, con el trace_id (a Loki, como los de Django).
import logging
import os

from opentelemetry import trace

logger = logging.getLogger(__name__)
_configurado = False


def activo() -> bool:
    return os.environ.get("OTEL_ENABLED", "").lower() in {"1", "true", "yes"}


def configurar(servicio: str, *, exportador=None, lector_metricas=None, exportador_logs=None) -> bool:
    """Trazas, métricas y logs por OTLP. `exportador`, `lector_metricas` y `exportador_logs`, solo para tests (en
    memoria)."""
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
    _logs_por_otlp(proveedor.resource, exportador_logs, en_pruebas=exportador is not None)

    # Métricas (módulo 85, ejercicio 2): se agregan en memoria y se envían cada OTEL_METRIC_EXPORT_INTERVAL ms
    from opentelemetry import metrics
    from opentelemetry.sdk.metrics import MeterProvider

    if lector_metricas is None and not exportador:
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

        lector_metricas = PeriodicExportingMetricReader(OTLPMetricExporter())
    if lector_metricas is not None:
        metrics.set_meter_provider(MeterProvider(resource=proveedor.resource, metric_readers=[lector_metricas]))

    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    # Un span por consulta, como psycopg en Django: el instrumentor envuelve create_async_engine, y cada motor que se
    # cree después (sqlalchemy_setup.iniciar(), al arrancar el proceso) sale instrumentado. skip_dep_check: la 0.66b1
    # declara sqlalchemy < 2.1 y, sin él, avisa y no instrumenta nada; con la 2.1 funciona (test_trazas_otel.py)
    SQLAlchemyInstrumentor().instrument(skip_dep_check=True)
    _configurado = True
    logger.info("OpenTelemetry activo")
    return True


def instrumentar_api(app) -> None:
    """Un span por petición HTTP, que continúa la traza si la petición trae `traceparent`."""
    if _configurado:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, excluded_urls="salud")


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
    logging.getLogger().addHandler(manejador)
