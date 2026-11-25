import json
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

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
