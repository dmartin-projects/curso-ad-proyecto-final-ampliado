"""Ejercicio 3 del 119: la Lambda de los tickets con client credentials y private_key_jwt en vez de la firma HMAC.
El mismo viaje de punta a punta que test_lectura_remota.py, con el token; y lo que cada uno protege."""

import base64
import json

import httpx
import pytest
from django.core.files.storage import default_storage
from django.test import Client

from core.infrastructure.identidad import fabrica
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.infrastructure.identidad.claves_de_servicio import jwk_publica, nueva_clave_de_servicio
from core.infrastructure.security.firma_de_peticiones import cabeceras
from finanzas.models import Movimiento
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.tests.infrastructure.flujo import registrar
from tickets.infrastructure import container
from tickets.infrastructure.lambda_ import handler
from tickets.infrastructure.remoto.api_de_tickets_http import ApiDeTicketsHttp
from tickets.models import Ticket
from tickets.tests.conftest import URL_IA, datos_ia, respuesta_ia
from tickets.tests.infrastructure.api.v1.test_api import escenario, subir  # noqa: F401 (fixtures)
from tickets.tests.infrastructure.api.v1.test_lectura_remota import SECRETO, _recibir, cola  # noqa: F401

pytestmark = pytest.mark.django_db
LEER = frozenset({"tickets:leer"})


def a_django(capturar):
    """Un transporte de httpx que entrega a las vistas de Django de verdad (sin red), con la cabecera Authorization."""
    django = Client()

    def responder(peticion: httpx.Request) -> httpx.Response:
        if peticion.url.path.startswith("/media/"):
            return httpx.Response(200, content=default_storage.open(peticion.url.path.removeprefix("/media/")).read())
        cabeceras_ = {
            k: v for k, v in peticion.headers.items() if k.lower() in ("authorization", "x-firma", "x-firma-momento")
        }
        with capturar(execute=True):
            r = django.generic(
                peticion.method, peticion.url.raw_path.decode(), peticion.content,
                content_type=peticion.headers.get("content-type", ""), headers=cabeceras_,
            )  # fmt: skip
        return httpx.Response(r.status_code, content=r.content, headers=dict(r.items()))

    return httpx.MockTransport(responder)


@pytest.fixture
def tickets_lambda(settings, monkeypatch, django_capture_on_commit_callbacks):
    """La Lambda como el cliente tickets-lambda: su clave (la pública, registrada), el token de la API y las vistas."""
    clave = nueva_clave_de_servicio()
    registrar(
        "tickets-lambda",
        tipo=TipoCliente.SERVICIO,
        scopes="tickets:leer",
        redirect_uris=(),
        jwks={"keys": [jwk_publica(clave)]},
    )  # fmt: skip — sin audiencias: su token es opaco, para la API de Django
    settings.TICKETS_LAMBDA_AUTENTICACION = "oauth"
    settings.CLIENTE_DE_SERVICIO = settings.CLIENTE_DE_SERVICIO | {"client_id": "tickets-lambda", "clave": clave}
    transporte = a_django(django_capture_on_commit_callbacks)
    monkeypatch.setattr(fabrica, "TRANSPORTE", transporte)  # el token endpoint
    http = httpx.Client(base_url="https://api.test", transport=transporte)  # las vistas
    api = ApiDeTicketsHttp(
        origen="https://api.test", auth=AuthDeServicio(fabrica.tokens_de_servicio(), None, LEER), cliente=http
    )
    monkeypatch.setattr(handler.container, "api_de_tickets", lambda: api)
    return api


def test_de_la_subida_a_la_lambda_y_vuelta_con_un_token(escenario, subir, cola, tickets_lambda, respx_mock, settings):  # noqa: F811
    hogar, roles, cuenta, _ = escenario
    respx_mock.post(URL_IA).mock(return_value=respuesta_ia(datos_ia()))
    ticket_id = subir(hogar, roles["miembro"], cuenta).json()["id"]

    assert handler.manejar(_recibir(cola, settings.TICKETS_SQS_URL)) == {"batchItemFailures": []}

    assert Ticket.objects.get(pk=ticket_id).estado == Ticket.Estado.PROCESADO
    assert Movimiento.objects.filter(hogar=hogar).count() == 1
    token = fabrica.tokens_de_servicio().token(None, LEER)
    assert token.startswith("gst_at_")  # sin audiencia: el opaco de la API, que Django busca en su base de datos


def test_el_container_de_la_lambda_elige_el_token(settings, tickets_lambda):
    api = container.api_de_tickets()
    assert api.auth is not None and api.auth.audiencia is None and api.auth.scopes == LEER


def test_un_token_de_otro_servicio_no_entra(cola):  # noqa: F811
    monitor = registrar("monitor", tipo=TipoCliente.SERVICIO, scopes="operaciones:leer", redirect_uris=())
    basic = base64.b64encode(f"monitor:{monitor.client_secret}".encode()).decode()
    datos = {"grant_type": "client_credentials", "scope": "operaciones:leer"}
    token = Client().post("/api/oauth/token/", datos, HTTP_AUTHORIZATION=f"Basic {basic}").json()["access_token"]
    r = Client().post(
        "/api/v1/interno/tickets/1/reclamar/", {}, content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}"
    )
    assert r.status_code == 403  # un servicio, pero sin tickets:leer


def test_lo_que_protege_cada_uno_la_firma_cubre_el_cuerpo_y_el_token_no(cola, tickets_lambda):  # noqa: F811
    """La firma HMAC cubre el método, la ruta y el CUERPO: cambiar un byte la rompe. Un bearer token no firma nada:
    quien lo tenga (5-10 minutos) manda lo que quiera a lo que su scope permita. El token da a cambio identidad por
    cliente, scopes, caducidad corta, revocación y rotación sin coordinar los dos lados (y el servidor no guarda un
    secreto de la Lambda). Lo que protege el cuerpo en el camino es TLS; si hace falta integridad de extremo a
    extremo (un mensaje que se guarda o se reenvía), se firman los dos: token para quién, firma para qué."""
    ruta = "/api/v1/interno/tickets/999/entregar/"
    firmado = json.dumps({"texto": "original", "ilegible": "borroso", "fallo": ""}).encode()
    cambiado = json.dumps({"texto": "cambiado", "ilegible": "otra cosa", "fallo": ""}).encode()
    firma = cabeceras(SECRETO, "POST", ruta, firmado)
    assert Client().post(ruta, cambiado, content_type="application/json", headers=firma).status_code == 403

    token = fabrica.tokens_de_servicio().token(None, LEER)
    r = Client().post(ruta, cambiado, content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert r.status_code == 200 and r.json() == {"estado": "omitido"}  # el cuerpo que sea: el token no lo cubre


def test_la_firma_sigue_valiendo(cola):  # noqa: F811
    ruta = "/api/v1/interno/tickets/1/reclamar/"
    assert Client().post(
        ruta, b"{}", content_type="application/json", headers=cabeceras(SECRETO, "POST", ruta, b"{}")
    ).status_code in (200, 204, 404)


def test_un_bearer_que_no_vale_es_401_y_sin_nada_403_como_en_el_86b(cola):  # noqa: F811
    ruta = "/api/v1/interno/tickets/1/reclamar/"
    r = Client().post(ruta, {}, content_type="application/json", HTTP_AUTHORIZATION="Bearer gst_at_inventado")
    assert r.status_code == 401 and "invalid_token" in r["WWW-Authenticate"]
    assert Client().post(ruta, {}, content_type="application/json").status_code == 403
