"""Un cliente de servicio con claves (private_key_jwt) y sus aserciones, para los tests (módulo 119)."""

import json
import time
import uuid

import jwt
from django.conf import settings
from django.test import Client
from jwcrypto import jwk

from core.infrastructure.identidad.claves_de_servicio import jwk_publica
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.tests.infrastructure.flujo import registrar

EMISOR = "http://localhost:8000/api/oauth"
TOKEN = "/api/oauth/token/"
MAQUETADOR = "https://maquetador.gastos.internal"
ESTADISTICAS = "https://estadisticas.gastos.internal"
TIPO = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"


def registrar_backend(*claves: str, client_id="gastos-backend"):
    """gastos-backend como en producción: dos audiencias, cada una con su scope, y sus claves públicas."""
    claves = claves or (settings.CLIENTE_DE_SERVICIO["clave"],)
    return registrar(
        client_id,
        tipo=TipoCliente.SERVICIO,
        scopes="maquetador:maquetar estadisticas:informes",
        redirect_uris=(),
        audiencias={MAQUETADOR: frozenset({"maquetador:maquetar"}), ESTADISTICAS: frozenset({"estadisticas:informes"})},
        jwks={"keys": [jwk_publica(c) for c in claves]},
    )


def asercion(clave: str | None = None, *, cabecera=None, alg="RS256", **claims) -> str:
    """Una aserción como la del cliente (tokens_de_servicio_oauth.py), con lo que cada test quiera cambiar."""
    clave = clave or settings.CLIENTE_DE_SERVICIO["clave"]
    ahora = int(time.time())
    base = {"iss": "gastos-backend", "sub": "gastos-backend", "aud": EMISOR, "iat": ahora, "exp": ahora + 60}
    base |= {"jti": uuid.uuid4().hex} | claims
    base = {k: v for k, v in base.items() if v is not None}
    kid = jwk.JWK.from_pem(clave.encode()).thumbprint()
    return jwt.encode(
        base, clave, algorithm=alg, headers={"typ": "client-authentication+jwt", "kid": kid} | (cabecera or {})
    )


def pedir(asercion_: str | None = None, *, resource=MAQUETADOR, scope="maquetador:maquetar", **extra):
    datos = {"grant_type": "client_credentials", "scope": scope, "client_assertion_type": TIPO}
    datos["client_assertion"] = asercion_ if asercion_ is not None else asercion()
    if resource is not None:
        datos["resource"] = resource
    datos = {k: v for k, v in (datos | extra).items() if v is not None}
    return Client().post(TOKEN, datos)


def jwks_del_servidor() -> dict:
    return json.loads(Client().get("/api/oauth/.well-known/jwks.json").content)
