"""Ejercicio 1 del 120: tokens ligados al certificado del cliente (RFC 8705 §3, `cnf.x5t#S256`), con el certificado
en la cabecera Client-Cert (RFC 9440) que pone el proxy que termina el mTLS. Solo si la petición viene del proxy."""

import base64
import hashlib

import jwt
import pytest
from django.test import Client

from core.tests import pki
from oauth.tests.infrastructure.servicio import TIPO, TOKEN, asercion, registrar_backend

pytestmark = pytest.mark.django_db
DER = base64.b64decode("".join((pki.directorio() / "backend" / "tls.crt").read_text().strip().splitlines()[1:-1]))
CABECERA = f":{base64.b64encode(DER).decode()}:"
HUELLA = base64.urlsafe_b64encode(hashlib.sha256(DER).digest()).rstrip(b"=").decode()


@pytest.fixture(autouse=True)
def backend(settings):
    settings.OAUTH_CLIENT_CERT_DESDE = ["10.0.5.0/24"]  # la red del proxy interno
    return registrar_backend()


def claims(client_cert: str | None, desde="10.0.5.2") -> dict:
    datos = {"grant_type": "client_credentials", "scope": "maquetador:maquetar", "client_assertion_type": TIPO}
    datos |= {"client_assertion": asercion(), "resource": "https://maquetador.gastos.internal"}
    cabeceras = {"Client-Cert": client_cert} if client_cert is not None else {}
    r = Client().post(TOKEN, datos, headers=cabeceras, REMOTE_ADDR=desde)
    assert r.status_code == 200, r.content
    return jwt.decode(r.json()["access_token"], options={"verify_signature": False})


def test_desde_el_proxy_el_token_queda_ligado_a_su_certificado():
    assert claims(CABECERA)["cnf"] == {"x5t#S256": HUELLA}


@pytest.mark.parametrize(
    ("cabecera", "desde"),
    [
        (CABECERA, "10.0.6.9"),  # la cabecera, puesta por otro contenedor (no el proxy): se ignora
        (None, "10.0.5.2"),  # sin certificado: un token como los del 119
        (base64.b64encode(DER).decode(), "10.0.5.2"),  # sin los «:» de RFC 9440
        (":no-es-base64!:", "10.0.5.2"),
        (f":{base64.b64encode(b'no es un certificado').decode()}:", "10.0.5.2"),
    ],
    ids=["otro-origen", "sin-cabecera", "sin-dos-puntos", "no-base64", "no-certificado"],
)
def test_si_no_viene_del_proxy_o_no_vale_no_hay_cnf(cabecera, desde):
    assert "cnf" not in claims(cabecera, desde)


def test_sin_redes_de_confianza_nunca(settings):
    settings.OAUTH_CLIENT_CERT_DESDE = []
    assert "cnf" not in claims(CABECERA)


def test_con_el_token_endpoint_del_proxy_django_pide_sus_tokens_con_su_certificado(settings):
    """OAUTH_TOKEN_URL_INTERNA=https://token-interno:8444/… (infra/caddy/interno.caddy): el cliente de tokens de
    gastos-backend usa su contexto de mTLS. Por http://, el de siempre."""
    import ssl

    from core.infrastructure.identidad import fabrica

    settings.CLIENTE_DE_SERVICIO = settings.CLIENTE_DE_SERVICIO | {
        "token_url": "https://token-interno:8444/api/oauth/token/"
    }
    contexto = fabrica.tokens_de_servicio()._verify
    assert isinstance(contexto, ssl.SSLContext) and contexto is fabrica.tls_de_servicio().contexto_ssl
    settings.CLIENTE_DE_SERVICIO = settings.CLIENTE_DE_SERVICIO | {"token_url": "http://web:8000/api/oauth/token/"}
    assert fabrica.tokens_de_servicio()._verify is True
