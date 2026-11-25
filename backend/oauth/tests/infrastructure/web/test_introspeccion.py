"""Ejercicio 1 del 119: introspección (RFC 7662). El JWT de servicio se comprueba en local y no se entera de que lo
han revocado; el servidor, sí. Para una operación de alto riesgo, el resource server pregunta."""

import base64

import jwt
import pytest
from django.test import Client

from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.tests.infrastructure.flujo import registrar
from oauth.tests.infrastructure.servicio import (
    EMISOR,
    ESTADISTICAS,
    TIPO,
    asercion,
    jwks_del_servidor,
    pedir,
    registrar_backend,
)

pytestmark = pytest.mark.django_db
INTROSPECT = "/api/oauth/introspect/"


def basic(client_id, secreto):
    return {"HTTP_AUTHORIZATION": "Basic " + base64.b64encode(f"{client_id}:{secreto}".encode()).decode()}


@pytest.fixture
def estadisticas():
    """El resource server que pregunta: un cliente de servicio con el scope `introspection` (y su secreto)."""
    return registrar("estadisticas", tipo=TipoCliente.SERVICIO, scopes="introspection", redirect_uris=())


@pytest.fixture
def token():
    registrar_backend()
    return pedir(resource=ESTADISTICAS, scope="estadisticas:informes").json()["access_token"]


def preguntar(token, cliente):
    return Client().post(INTROSPECT, {"token": token}, **basic("estadisticas", cliente.client_secret))


def valido_en_local(token) -> bool:
    clave = jwt.PyJWK(jwks_del_servidor()["keys"][0]).key
    return bool(jwt.decode(token, clave, algorithms=["RS256"], audience=ESTADISTICAS, issuer=EMISOR))


def test_un_token_vivo(token, estadisticas):
    r = preguntar(token, estadisticas)
    assert r.status_code == 200
    datos = r.json()
    assert datos["active"] is True and datos["client_id"] == "gastos-backend" and datos["aud"] == [ESTADISTICAS]
    assert datos["scope"] == "estadisticas:informes"


def test_revocado_sigue_valiendo_en_local_pero_no_para_el_servidor(token, estadisticas):
    revocar = {"token": token, "client_assertion_type": TIPO, "client_assertion": asercion()}
    assert Client().post("/api/oauth/revoke_token/", revocar).status_code == 200  # gastos-backend, con su aserción

    assert valido_en_local(token)  # la firma, el aud y el exp siguen bien: hasta que caduque, en local vale
    assert preguntar(token, estadisticas).json() == {"active": False}  # preguntando, no


def test_un_token_que_no_existe_o_no_es_nuestro(estadisticas):
    assert preguntar("gst_at_inventado", estadisticas).json() == {"active": False}


def test_solo_pregunta_quien_tiene_el_scope(token):
    """DOT deja a cualquier cliente confidencial; aquí, solo a los registrados con `introspection` (RFC 7662 §4)."""
    monitor = registrar("monitor", tipo=TipoCliente.SERVICIO, scopes="operaciones:leer", redirect_uris=())
    r = Client().post(INTROSPECT, {"token": token}, **basic("monitor", monitor.client_secret))
    assert r.status_code in (401, 403) and "active" not in r.content.decode()


def test_el_discovery_dice_donde_preguntar():
    meta = Client().get("/api/oauth/.well-known/openid-configuration").json()
    assert meta["introspection_endpoint"] == f"{EMISOR}/introspect/"
