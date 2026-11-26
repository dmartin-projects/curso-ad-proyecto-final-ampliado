"""Ejercicio 3 del 123: gastos-cli (con su gst_at_) pide una vista previa. Django cambia ESE token por uno para
estadísticas en nombre de la persona (subject_token_type access_token); el del CLI no sale de Django."""

import importlib.util
from pathlib import Path

import httpx
import jwt
import pytest
from django.conf import settings as ajustes
from django.core.cache import cache
from django.test import Client
from rest_framework.test import APIClient

from informes.tests.infrastructure.api.v1.test_vista_previa_con_estadisticas import SECCION, pdf, url
from informes.tests.infrastructure.pdf.test_maquetador_weasyprint import texto_pdf
from oauth.models import IntercambioDeToken
from oauth.tests.infrastructure.flujo import registrar, tokens

pytestmark = pytest.mark.django_db
ACCESS_TOKEN = "urn:ietf:params:oauth:token-type:access_token"

_ruta = Path(ajustes.BASE_DIR).parent / "cli" / "gastos_cli.py"
_spec = importlib.util.spec_from_file_location("gastos_cli", _ruta)
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)


@pytest.fixture(autouse=True)
def cache_vacia():
    cache.clear()  # el circuito y los throttles


def con_token(token) -> APIClient:
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api


@pytest.fixture
def del_cli():
    registrar()
    return lambda usuario, scope="openid gastos:leer": tokens(usuario, scope=scope)["access_token"]


def test_la_vista_previa_con_el_gst_at_del_cli(hogar_con_datos, estadisticas, del_cli):
    hogar, roles = hogar_con_datos
    lector = roles["lector"]

    assert SECCION in pdf(con_token(del_cli(lector)).get(url(hogar)))

    (delegado,) = estadisticas.autorizaciones
    claims = jwt.decode(delegado, options={"verify_signature": False})
    assert claims["sub"] == str(lector.pk) and claims["act"] == {"sub": "gastos-backend"} and "sid" not in claims
    assert IntercambioDeToken.objects.get().tipo_de_sujeto == ACCESS_TOKEN


def test_sin_gastos_leer_ni_vista_previa_ni_intercambio(hogar_con_datos, estadisticas, del_cli):
    hogar, roles = hogar_con_datos
    assert con_token(del_cli(roles["lector"], "openid email")).get(url(hogar)).status_code == 403
    assert estadisticas.autorizaciones == [] and not IntercambioDeToken.objects.exists()


def test_lo_demas_de_los_informes_no_se_delega(hogar_con_datos, estadisticas, del_cli):
    hogar, roles = hogar_con_datos
    api = con_token(del_cli(roles["admin"]))
    assert api.get(f"/api/v1/hogares/{hogar.pk}/informes/").status_code == 403
    assert api.post(f"/api/v1/hogares/{hogar.pk}/informes/", {"mes": "2026-10"}).status_code == 403


def test_de_otro_hogar_tampoco(hogar_con_datos, estadisticas, del_cli):
    hogar, roles = hogar_con_datos
    assert con_token(del_cli(roles["ajeno"])).get(url(hogar)).status_code == 404
    assert estadisticas.autorizaciones == []


def test_la_orden_del_cli(hogar_con_datos, estadisticas, del_cli, monkeypatch):
    """vista_previa() del CLI de verdad, con su `llamar`, contra la API servida por el Client de pruebas."""
    hogar, roles = hogar_con_datos
    token = del_cli(roles["lector"])
    monkeypatch.setattr(cli, "access_token", lambda http, almacen, emisor: token)  # como si ya hubiera entrado

    def a_django(peticion: httpx.Request) -> httpx.Response:
        r = Client().generic(
            peticion.method, peticion.url.raw_path.decode(), HTTP_AUTHORIZATION=peticion.headers["Authorization"]
        )
        cuerpo = b"".join(r.streaming_content) if r.streaming else r.content
        return httpx.Response(r.status_code, headers=dict(r.items()), content=cuerpo)

    with httpx.Client(transport=httpx.MockTransport(a_django)) as http:
        contenido = cli.vista_previa(http, None, hogar.pk, "2026-10", emisor="http://testserver/api/oauth")

    assert SECCION in texto_pdf(contenido)
