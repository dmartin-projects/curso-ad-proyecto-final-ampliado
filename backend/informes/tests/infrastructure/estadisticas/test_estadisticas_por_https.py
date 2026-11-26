"""EstadisticasPorHttp con mTLS (módulo 120), contra un servidor HTTPS de verdad en un puerto libre que, como el
listener interno de estadísticas, exige un certificado de cliente de nuestra CA. Lo que se prueba es el lado de Django:
presenta el certificado de gastos-backend y comprueba el del servidor (CA, vigencia y nombre). Los ataques contra el
servidor (sin certificado, otra CA, otro servicio, caducado) están en los tests de estadísticas."""

import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from django.core.cache import cache

from core.domain.vo.mes import Mes
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio
from core.tests import pki
from core.tests.fakes.tokens_de_servicio_fake import TokensDeServicioFake
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.infrastructure.estadisticas.estadisticas_por_http import SCOPES_DE_SERVICIO as SCOPES
from informes.infrastructure.estadisticas.estadisticas_por_http import EstadisticasPorHttp, Transitorio
from informes.tests.infrastructure.estadisticas.test_estadisticas_por_http import RESUMEN


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()


class Interno:
    """Un HTTPS que pide certificado de cliente (CERT_REQUIRED, CA de los tests) y apunta el CN de cada uno."""

    def __init__(self, tls: Path):
        self.clientes: list[str] = []
        self.cabeceras: list[dict] = []  # las de cada petición (módulo 124: el traceparent)
        interno = self

        class Manejador(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                sujeto = dict(x[0] for x in self.connection.getpeercert()["subject"])
                interno.clientes.append(sujeto["commonName"])
                interno.cabeceras.append({k.lower(): v for k, v in self.headers.items()})
                cuerpo = json.dumps(RESUMEN).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def log_message(self, *args):
                pass

        contexto = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH, cafile=pki.directorio() / "ca" / "ca.crt")
        contexto.verify_mode = ssl.CERT_REQUIRED
        contexto.load_cert_chain(tls / "tls.crt", tls / "tls.key")
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.servidor.socket = contexto.wrap_socket(self.servidor.socket, server_side=True)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"https://localhost:{self.servidor.server_port}"

    def parar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


@pytest.fixture
def interno(tmp_path):
    abiertos = []

    def _arrancar(tls: Path | None = None) -> Interno:
        s = Interno(tls or pki.directorio() / "estadisticas")
        abiertos.append(s)
        return s

    yield _arrancar
    for s in abiertos:
        s.parar()


def adapter(url: str, tls: TlsDeServicio | None = None) -> EstadisticasPorHttp:
    return EstadisticasPorHttp(
        url,
        auth=AuthDeServicio(TokensDeServicioFake(), "https://estadisticas.gastos.internal", SCOPES),
        circuito=CircuitBreaker(f"estadisticas:{url}", umbral=5, enfriamiento=30, cuentan=(Transitorio,)),
        tls=tls or TlsDeServicio(pki.directorio() / "backend"),
        dormir=lambda s: None,
    )


def test_con_mtls_presenta_el_certificado_de_gastos_backend(interno):
    servidor = interno()
    assert adapter(servidor.url).del_mes(7, Mes(2026, 10)).dia_de_mas_gasto.dia == 5
    assert servidor.clientes == ["gastos-backend"]


@pytest.mark.parametrize(
    "como",
    [
        {"identidad": "estadisticas-interno", "de": "otra"},  # su nombre, pero de otra CA
        {"identidad": "estadisticas-interno", "caducado": True},
        {"identidad": "maquetador", "desarrollo": False},  # de la CA y vigente, pero de otro servicio (otro nombre)
    ],
    ids=["otra-ca", "caducado", "otro-nombre"],
)
def test_no_manda_el_token_a_un_servidor_que_no_es_estadisticas(interno, tmp_path, como, caplog):
    if como.get("de") == "otra":
        como["de"] = pki.script().crear_ca("Otra CA (un atacante)")
    servidor = interno(pki.emitir_en(tmp_path, **como))

    with pytest.raises(EstadisticasNoDisponiblesException) as e:
        adapter(servidor.url).del_mes(7, Mes(2026, 10))

    assert e.value.motivo.endswith("ConnectError") and servidor.clientes == []  # ni llegó la petición
    assert "CERTIFICATE_VERIFY_FAILED" in caplog.text  # el porqué, en el log


def test_sin_su_certificado_de_cliente_el_servidor_corta(interno, tmp_path):
    """Un gastos-backend con un certificado de otra CA: el servidor no lo acepta (en TLS 1.3, lo dice después del
    handshake del cliente: un error al leer la respuesta). Transitorio para el adapter, y nada llega."""
    otra = pki.script().crear_ca("Otra CA (un atacante)")
    impostor = pki.emitir_en(tmp_path, "gastos-backend", de=otra)
    # Confía en nuestra CA para el servidor; su propio certificado, de la otra
    (impostor / "ca.crt").write_bytes((pki.directorio() / "ca" / "ca.crt").read_bytes())
    servidor = interno()

    with pytest.raises(EstadisticasNoDisponiblesException):
        adapter(servidor.url, TlsDeServicio(impostor)).del_mes(7, Mes(2026, 10))

    assert servidor.clientes == []


def test_el_contexto_tls_solo_confia_en_nuestras_ca_y_pide_tls_1_3():
    contexto = TlsDeServicio(pki.directorio() / "backend").contexto_ssl
    assert contexto.minimum_version is ssl.TLSVersion.TLSv1_3 and contexto.check_hostname
    assert [c["subject"] for c in contexto.get_ca_certs()] == [
        ((("organizationName", "Gastos"),), (("commonName", "Gastos CA interna (tests)"),))
    ]
