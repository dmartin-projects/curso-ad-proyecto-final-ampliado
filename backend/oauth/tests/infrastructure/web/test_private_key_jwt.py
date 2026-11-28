"""private_key_jwt (RFC 7523 y el RFC 10070, que lo actualiza), módulo 119: el cliente se autentica con una aserción
firmada con su clave privada. Cada regla, con su ataque (como los del 90): la aserción que se repite, la que se hizo
para el token endpoint, la caducada, la de una clave que no está registrada…"""

import base64
import logging
import time

import jwt
import pytest
from django.test import Client
from oauth2_provider.models import Application

from core.infrastructure.identidad.claves_de_servicio import nueva_clave_de_servicio
from oauth.tests.infrastructure.servicio import EMISOR, TIPO, TOKEN, asercion, pedir, registrar_backend

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def backend():
    return registrar_backend()


def rechazada(r):
    return r.status_code == 401 and r.json()["error"] == "invalid_client" and "access_token" not in r.json()


def test_con_su_clave_entra():
    assert pedir().status_code == 200


def test_la_misma_asercion_dos_veces_no(caplog):
    una = asercion()
    assert pedir(una).status_code == 200
    with caplog.at_level(logging.INFO):
        assert rechazada(pedir(una))  # quien la ha visto pasar (un log, un proxy) no puede reutilizarla
    assert "jti repetido" in caplog.text


def test_el_aud_es_el_issuer_y_no_la_url_del_token_endpoint(caplog):
    """RFC 10070: con el `aud` que dejaba el RFC 7523 (el token endpoint, que el cliente lee de los metadatos), un
    servidor que anuncia como suyo el endpoint de otro recibe una aserción que vale en ese otro (audience injection).
    Solo el issuer, como único valor."""
    with caplog.at_level(logging.INFO):
        assert rechazada(pedir(asercion(aud=f"{EMISOR}/token/")))
        assert rechazada(pedir(asercion(aud=f"{EMISOR}/token")))
    assert "aud es el token endpoint" in caplog.text
    assert rechazada(pedir(asercion(aud=[EMISOR, "https://otro.example.com"])))  # varios: tampoco
    assert rechazada(pedir(asercion(aud="https://otro.example.com/oauth")))
    assert pedir(asercion(aud=[EMISOR])).status_code == 200  # una lista de uno es el mismo valor


def test_caducada_o_demasiado_larga(caplog):
    ahora = int(time.time())
    with caplog.at_level(logging.INFO):
        assert rechazada(pedir(asercion(iat=ahora - 120, exp=ahora - 60)))
        assert rechazada(pedir(asercion(exp=ahora + 3600)))  # una «aserción» de una hora es un secreto con otro nombre
        assert rechazada(pedir(asercion(iat=ahora - 50, exp=ahora + 50)))  # 100 s de vida
    assert "caducada" in caplog.text and "vive más de 60 s" in caplog.text


@pytest.mark.parametrize("falta", ["exp", "jti", "aud", "sub"])
def test_sin_un_claim_obligatorio(falta):
    assert rechazada(pedir(asercion(**{falta: None})))


def test_una_clave_que_no_esta_registrada(caplog):
    otra = nueva_clave_de_servicio()
    with caplog.at_level(logging.INFO):
        assert rechazada(pedir(asercion(otra)))  # su kid no está
        mismo_kid = jwt.get_unverified_header(asercion())["kid"]
        assert rechazada(pedir(asercion(otra, cabecera={"kid": mismo_kid})))  # con el kid bueno: la firma no cuadra
    assert "clave no registrada" in caplog.text


def test_alg_none_y_hs256_con_la_clave_publica():
    claims = {"iss": "gastos-backend", "sub": "gastos-backend", "aud": EMISOR, "exp": int(time.time()) + 60, "jti": "a"}
    sin_firma = jwt.encode(claims, None, algorithm="none")
    assert rechazada(pedir(sin_firma))
    # La confusión de algoritmos: HS256 con la clave PÚBLICA (que cualquiera puede leer) como secreto
    publica = Application.objects.get(client_id="gastos-backend").cliente_gastos.jwks["keys"][0]
    hs = jwt.encode(claims | {"jti": "b"}, publica["n"], algorithm="HS256", headers={"kid": publica["kid"]})
    assert rechazada(pedir(hs))


def test_un_access_token_no_es_una_asercion():
    """typ: un at+jwt (o un ID token, que va firmado por el servidor y no por el cliente) no sirve para autenticarse."""
    assert rechazada(pedir(asercion(cabecera={"typ": "at+jwt"})))
    assert pedir(asercion(cabecera={"typ": "JWT"})).status_code == 200  # el genérico se admite (RFC 7523)


def test_iss_sub_y_client_id_tienen_que_ser_el_mismo():
    registrar_backend(nueva_clave_de_servicio(), client_id="otro-servicio")
    assert rechazada(pedir(asercion(sub="otro-servicio")))
    assert rechazada(pedir(asercion(), client_id="otro-servicio"))


def test_otro_tipo_de_asercion_o_repetida():
    assert rechazada(pedir(client_assertion_type="urn:ietf:params:oauth:client-assertion-type:saml2-bearer"))
    datos = {
        "grant_type": "client_credentials",
        "scope": "maquetador:maquetar",
        "resource": "https://maquetador.gastos.internal",
    }
    datos |= {"client_assertion_type": TIPO, "client_assertion": [asercion(), asercion()]}
    r = Client().post(TOKEN, datos)  # DOT se quedaría con la última: el token endpoint lo rechaza antes (RFC 6749 §3.2)
    assert r.status_code == 400 and r.json()["error"] == "invalid_request"


def test_un_cliente_con_claves_no_entra_con_el_secreto():
    """DOT guarda un secreto para todo cliente confidencial; este no se ha enseñado nunca, pero aunque alguien lo
    tuviera (o lo forzara en la base de datos), con claves registradas solo vale la aserción."""
    app = Application.objects.get(client_id="gastos-backend")
    app.client_secret, app.hash_client_secret = "conocido", True
    app.save()
    basic = base64.b64encode(b"gastos-backend:conocido").decode()
    datos = {
        "grant_type": "client_credentials",
        "scope": "maquetador:maquetar",
        "resource": "https://maquetador.gastos.internal",
    }
    assert rechazada(Client().post(TOKEN, datos, HTTP_AUTHORIZATION=f"Basic {basic}"))


def test_la_respuesta_no_dice_que_ha_fallado():
    r = pedir(asercion(aud=f"{EMISOR}/token/"))
    assert r.json() == {"error": "invalid_client"}  # el motivo, al log del servidor (lo prueba quien lo mira)
