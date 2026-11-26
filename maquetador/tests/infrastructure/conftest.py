import datetime as dt
import importlib.util
import json
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

import grpc
import jwt
import pypdfium2 as pdfium
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from maquetador.infrastructure.security.validador_de_tokens import ValidadorDeTokens

GENERADO = datetime(2026, 11, 1, 7, 0, tzinfo=ZoneInfo("Europe/Madrid"))

# ── Módulo 119: el authorization server de los tests (su clave, su JWKS y los tokens que firmaría) ──
EMISOR = "http://localhost:8000/api/oauth"
AUDIENCIA = "https://maquetador.gastos.internal"
KID = "clave-de-los-tests"


def nueva_clave() -> str:
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return clave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


CLAVE = nueva_clave()


def jwks(*claves: tuple[str, str]) -> dict:
    """El JWKS del servidor: (kid, pem privado) → la pública de cada una."""
    claves = claves or ((KID, CLAVE),)
    publicas = []
    for kid, pem in claves:
        publica = serialization.load_pem_private_key(pem.encode(), None).public_key()
        publicas.append(json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(publica)) | {"kid": kid, "alg": "RS256"})
    return {"keys": publicas}


def token(*, scope="maquetador:maquetar", clave=CLAVE, kid=KID, typ="at+jwt", alg="RS256", vida=3600, **claims) -> str:
    """Un JWT de servicio como los del 119 (oauth/infrastructure/server/tokens_de_servicio.py). `claims` cambia (o, con
    None, quita) cualquiera."""
    ahora = int(time.time())
    base = {"iss": EMISOR, "sub": "gastos-backend", "client_id": "gastos-backend", "aud": AUDIENCIA, "scope": scope}
    base |= {"iat": ahora, "exp": ahora + vida, "jti": uuid.uuid4().hex} | claims
    base = {k: v for k, v in base.items() if v is not None}
    return jwt.encode(base, clave if alg != "none" else None, algorithm=alg, headers={"typ": typ, "kid": kid})


def autorizado(**cambios) -> tuple[tuple[str, str], ...]:
    return (("authorization", f"Bearer {token(**cambios)}"),)


AUTORIZADO = autorizado()


class ClavesFijas:
    """Lo que hace ClavesDelEmisor, con un JWKS fijo y sin red: la pública del kid del token."""

    def __init__(self, conjunto: dict | None = None):
        self.conjunto = jwt.PyJWKSet.from_dict(conjunto or jwks())

    def clave(self, token_: str):
        kid = jwt.get_unverified_header(token_).get("kid")
        for clave in self.conjunto.keys:
            if clave.key_id == kid:
                return clave.key
        raise jwt.PyJWKClientError(f"kid {kid!r} desconocido")


def validador(claves=None) -> ValidadorDeTokens:
    return ValidadorDeTokens(claves or ClavesFijas(), emisor=EMISOR, audiencia=AUDIENCIA)


def texto_pdf(contenido: bytes) -> str:
    """El texto del PDF, como en los tests del 78: los bytes no se comparan (llevan la fecha de creación)."""
    pdf = pdfium.PdfDocument(contenido)
    try:
        return "\n".join(p.get_textpage().get_text_range() for p in pdf)
    finally:
        pdf.close()


@pytest.fixture
def generado():
    return GENERADO


class Emisor:
    """El JWKS del authorization server por HTTP, en un puerto libre (módulo 119). `conjunto` y `caido`, a gusto."""

    def __init__(self):
        self.conjunto, self.peticiones, self.caido = jwks(), 0, False
        emisor = self

        class Manejador(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                emisor.peticiones += 1
                if emisor.caido:
                    self.send_response(503)
                    self.end_headers()
                    return
                cuerpo = json.dumps(emisor.conjunto).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(cuerpo)

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}/jwks.json"


@pytest.fixture
def emisor():
    e = Emisor()
    yield e
    e.servidor.shutdown()


# ── Módulo 120: la PKI de los tests, con el MISMO script que en desarrollo y en producción (infra/ca/crear.py) ──
def _script_de_la_ca():
    ruta = Path(__file__).resolve().parents[3] / "infra" / "ca" / "crear.py"
    spec = importlib.util.spec_from_file_location("infra_ca_crear", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses lo busca ahí
    spec.loader.exec_module(modulo)
    return modulo


ca = _script_de_la_ca()


@dataclass(frozen=True)
class Cliente:
    """Lo que tendría un cliente: las CA en las que confía y, si lo tiene, su certificado y su clave."""

    confianza: bytes
    certificado: bytes | None = None
    clave: bytes | None = None

    def credenciales(self) -> grpc.ChannelCredentials:
        return grpc.ssl_channel_credentials(self.confianza, self.clave, self.certificado)


@dataclass(frozen=True)
class Pki:
    directorio: Path  # <directorio>/maquetador/{ca.crt,tls.crt,tls.key}: el MAQUETADOR_TLS_DIR de los tests
    clientes: dict[str, Cliente]

    @property
    def maquetador(self) -> Path:
        return self.directorio / "maquetador"


def _cliente(emitido, confianza: bytes) -> Cliente:
    return Cliente(confianza, ca.pem_certificado(emitido.certificado), ca.pem_clave(emitido.clave))


@pytest.fixture(scope="session")
def pki(tmp_path_factory) -> Pki:
    """La CA de los tests y los clientes de los ataques. El servidor, con localhost (como en desarrollo)."""
    directorio = tmp_path_factory.mktemp("pki")
    buena, otra = ca.crear_ca("Gastos CA interna (tests)"), ca.crear_ca("Otra CA (un atacante)")
    confianza = ca.pem_certificado(buena.certificado)
    servidor = ca.emitir(buena, ca.SERVICIOS["maquetador"], desarrollo=True)
    ca.guardar([servidor], confianza, directorio)
    backend = ca.SERVICIOS["gastos-backend"]
    hace_cien_dias = datetime.now(dt.UTC) - dt.timedelta(days=100)
    otro_servicio = ca.Perfil(
        "estadisticas-consumidor", "estadisticas", ("estadisticas-consumidor",), frozenset({ca.CLIENTE})
    )
    clientes = {
        "gastos-backend": _cliente(ca.emitir(buena, backend), confianza),
        "sin-certificado": Cliente(confianza),
        "otra-ca": _cliente(ca.emitir(otra, backend), confianza),  # mismo nombre, otra CA
        "otro-servicio": _cliente(ca.emitir(buena, otro_servicio), confianza),  # de la CA, pero no el permitido
        "caducado": _cliente(ca.emitir(buena, backend, ahora=hace_cien_dias), confianza),  # venció hace 10 días
        "el-del-servidor": _cliente(servidor, confianza),  # el del maquetador: solo serverAuth
        "gastos-backend-otra-clave": _cliente(ca.emitir(buena, backend), confianza),  # ejercicio 1: otra emisión
    }
    return Pki(directorio, clientes)


# ── OpenTelemetry en memoria (módulo 124) ──
class Telemetria:
    """Lo que ha generado el código bajo prueba: spans, métricas y logs."""

    def __init__(self, trazas, metricas, logs):
        self._trazas, self._metricas, self._logs = trazas, metricas, logs

    def spans(self, nombre=None):
        return [s for s in self._trazas.get_finished_spans() if nombre is None or s.name == nombre]

    def logs(self):
        return [r.log_record for r in self._logs.get_finished_logs()]

    def metrica(self, nombre) -> dict:
        """{atributos (tupla ordenada): cuántas medidas} de un histograma; acumulativo en toda la sesión."""
        datos = self._metricas.get_metrics_data()
        valores = {}
        for rm in datos.resource_metrics if datos else []:
            for sm in rm.scope_metrics:
                for m in sm.metrics:
                    if m.name == nombre:
                        for p in m.data.data_points:
                            valores[tuple(sorted(p.attributes.items()))] = p.count
        return valores


@pytest.fixture(scope="session")
def _telemetria_sesion():
    # Los proveedores globales de OpenTelemetry se fijan UNA vez por proceso: el primer test que los pide los configura
    from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from maquetador.infrastructure.telemetry import telemetria

    trazas, metricas, logs = InMemorySpanExporter(), InMemoryMetricReader(), InMemoryLogRecordExporter()
    assert telemetria.configurar("maquetador-tests", exportador=trazas, lector=metricas, exportador_logs=logs)
    return Telemetria(trazas, metricas, logs)


@pytest.fixture
def telemetria(_telemetria_sesion):
    _telemetria_sesion._trazas.clear()
    _telemetria_sesion._logs.clear()
    return _telemetria_sesion
