"""Los tokens de servicio (módulo 119): un JWT (RFC 9068) para UNA audiencia, solo para los clientes de servicio que
piden un `resource` suyo, y el orden en que se valida ese `resource`."""

import base64
from datetime import timedelta

import jwt
import pytest
from django.test import Client
from django.utils import timezone
from oauth2_provider.models import AccessToken

from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.infrastructure.server import tokens_de_servicio
from oauth.tests.infrastructure.flujo import registrar
from oauth.tests.infrastructure.servicio import (
    EMISOR,
    ESTADISTICAS,
    MAQUETADOR,
    asercion,
    jwks_del_servidor,
    pedir,
    registrar_backend,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def backend():
    return registrar_backend()


def leer(token, audiencia=MAQUETADOR):
    """Lo que hace el resource server (RFC 9068 §4): typ, firma con el JWKS, iss, aud y exp."""
    cabecera = jwt.get_unverified_header(token)
    assert cabecera["typ"] == "at+jwt"
    clave = next(k for k in jwks_del_servidor()["keys"] if k["kid"] == cabecera["kid"])
    return jwt.decode(token, jwt.PyJWK(clave).key, algorithms=["RS256"], audience=audiencia, issuer=EMISOR)


def test_un_jwt_para_el_maquetador(time_machine):
    r = pedir()
    assert r.status_code == 200, r.content
    cuerpo = r.json()
    assert cuerpo["expires_in"] == 300 and cuerpo["token_type"] == "Bearer" and "refresh_token" not in cuerpo
    claims = leer(cuerpo["access_token"])
    assert claims | {"iat": 0, "exp": 0, "jti": ""} == {
        "iss": EMISOR,
        "sub": "gastos-backend",
        "client_id": "gastos-backend",
        "aud": MAQUETADOR,
        "scope": "maquetador:maquetar",
        "iat": 0,
        "exp": 0,
        "jti": "",
    }
    assert claims["exp"] - claims["iat"] == 300 and len(claims["jti"]) == 32


def test_el_jwt_se_guarda_como_cualquier_token_con_su_hash_su_audiencia_y_su_vida():
    antes = timezone.now()
    token = pedir().json()["access_token"]
    fila = AccessToken.objects.get()
    assert fila.token != token and fila.application.client_id == "gastos-backend" and fila.user is None
    assert fila.resource == [MAQUETADOR]
    assert antes + timedelta(seconds=295) < fila.expires < timezone.now() + timedelta(seconds=305)


def test_cada_audiencia_con_su_scope():
    assert leer(pedir(resource=ESTADISTICAS, scope="estadisticas:informes").json()["access_token"], ESTADISTICAS)
    r = pedir(resource=ESTADISTICAS, scope="maquetador:maquetar")  # un scope suyo, pero de otro servicio
    assert r.status_code == 400 and r.json()["error"] == "invalid_scope"


def test_el_resource_se_normaliza_antes_de_generar_el_token(monkeypatch):
    """🔎 oauthlib llama al generador ANTES de que DOT normalice `resource` (al guardar el token). Si la audiencia se
    decidiera dentro del generador, vería el texto crudo del cuerpo; este test fija que llega ya validada."""
    vistos = []
    firmar = tokens_de_servicio.firmar

    def espiar(request):
        vistos.append((request.resource, request.audiencia_de_servicio))
        return firmar(request)

    monkeypatch.setattr(tokens_de_servicio, "firmar", espiar)
    token = pedir(resource="HTTPS://Maquetador.Gastos.Internal:443/").json()["access_token"]

    assert vistos == [([MAQUETADOR], MAQUETADOR)]
    assert leer(token)["aud"] == MAQUETADOR


@pytest.mark.parametrize(
    "resource, motivo",
    [
        (None, "sin resource"),
        ([MAQUETADOR, ESTADISTICAS], "dos"),
        ("https://otro.gastos.internal", "no registrado"),
        ("urn:gastos:maquetador", "urn"),
        ("https://maquetador.gastos.internal#x", "con fragmento"),
    ],
    ids=["sin-resource", "dos-audiencias", "no-registrado", "urn", "fragmento"],
)
def test_un_resource_que_no_es_uno_de_los_suyos_es_invalid_target(monkeypatch, resource, motivo):
    llamado = []
    monkeypatch.setattr(tokens_de_servicio, "firmar", lambda r: llamado.append(r) or "x")
    r = pedir(resource=resource)
    assert r.status_code == 400 and r.json()["error"] == "invalid_target", motivo
    assert llamado == [] and not AccessToken.objects.exists()  # ni se genera ni se guarda


def test_urn_no_vale_como_resource_en_dot_3_4_1():
    """🔎 Comprobado: DOT exige un `resource` con esquema y host (_validate_resource_uris), así que las audiencias son
    URLs internas (https://maquetador.gastos.internal), no `urn:gastos:maquetador`."""
    r = pedir(resource="urn:gastos:maquetador")
    assert "absolute URI with a scheme and host" in r.json()["error_description"]


def test_un_cliente_sin_audiencias_sigue_recibiendo_un_token_opaco_y_no_puede_pedir_resource():
    monitor = registrar("monitor", tipo=TipoCliente.SERVICIO, scopes="operaciones:leer", redirect_uris=())
    basic = {"HTTP_AUTHORIZATION": "Basic " + base64.b64encode(f"monitor:{monitor.client_secret}".encode()).decode()}
    datos = {"grant_type": "client_credentials", "scope": "operaciones:leer"}

    opaco = Client().post("/api/oauth/token/", datos, **basic).json()
    assert opaco["access_token"].startswith("gst_at_") and opaco["expires_in"] == 600

    r = Client().post("/api/oauth/token/", datos | {"resource": MAQUETADOR}, **basic)
    assert r.status_code == 400 and r.json()["error"] == "invalid_target"


def test_el_discovery_anuncia_private_key_jwt():
    meta = Client().get("/api/oauth/.well-known/openid-configuration").json()
    assert "private_key_jwt" in meta["token_endpoint_auth_methods_supported"]
    assert meta["token_endpoint_auth_signing_alg_values_supported"] == ["RS256", "ES256"]


def test_el_kid_del_jwt_es_el_de_la_clave_de_los_id_tokens():
    """La misma clave y el mismo JWKS que los ID tokens (decisión del 119): el `typ` es lo que los distingue."""
    cabecera = jwt.get_unverified_header(pedir().json()["access_token"])
    assert [k["kid"] for k in jwks_del_servidor()["keys"]] == [cabecera["kid"]]


def test_una_asercion_vale_aunque_no_mande_client_id():
    assert pedir(asercion()).status_code == 200
    assert pedir(asercion(), client_id="gastos-backend").status_code == 200
