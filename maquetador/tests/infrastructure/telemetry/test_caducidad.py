"""La métrica de caducidad (módulo 120): los días que le quedan al certificado del servicio y a su CA, exportados."""

import datetime as dt

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from maquetador.infrastructure.telemetry import caducidad
from tests.infrastructure.conftest import ca


def test_los_dias_del_certificado_y_de_cada_ca(tmp_path):
    ahora = dt.datetime(2026, 11, 25, tzinfo=dt.UTC)
    autoridad = ca.crear_ca("CA de la prueba", ahora=ahora)
    otra = ca.crear_ca("CA nueva (rotación)", dias=30, ahora=ahora)
    emitido = ca.emitir(autoridad, ca.SERVICIOS["maquetador"], ahora=ahora - dt.timedelta(days=80))
    confianza = ca.pem_certificado(autoridad.certificado) + ca.pem_certificado(otra.certificado)
    ca.guardar([emitido], confianza, tmp_path)

    medidas = caducidad.dias_restantes(tmp_path / "maquetador", ahora=ahora)

    assert medidas == [
        (10.0, {"certificado": "maquetador", "tipo": "servicio"}),  # 90 días, emitido hace 80
        (1825.0, {"certificado": "CA de la prueba", "tipo": "ca"}),
        (30.0, {"certificado": "CA nueva (rotación)", "tipo": "ca"}),
    ]


def test_el_gauge_exportado(pki, monkeypatch):
    lector = InMemoryMetricReader()
    proveedor = MeterProvider(metric_readers=[lector])
    monkeypatch.setattr("opentelemetry.metrics.get_meter", proveedor.get_meter)

    caducidad.registrar(pki.maquetador)

    metricas = [m for rm in lector.get_metrics_data().resource_metrics for sm in rm.scope_metrics for m in sm.metrics]
    (metrica,) = [m for m in metricas if m.name == "gastos.tls.dias_restantes"]
    puntos = {p.attributes["tipo"]: p.value for p in metrica.data.data_points}
    assert 89 < puntos["servicio"] <= 90 and puntos["ca"] > 1800
    assert metrica.unit == "{dia}"
