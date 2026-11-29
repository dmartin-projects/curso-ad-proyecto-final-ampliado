"""Ejercicio 1 del 119: una operación de alto riesgo (borrar la proyección de un hogar) que, además del JWT en local,
pregunta al authorization server si el token sigue vivo (RFC 7662)."""

import base64
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.dependencies.cliente_con_certificado import cliente_con_certificado
from estadisticas.infrastructure.database.models.movimiento_model import MovimientoModel
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import sesion
from estadisticas.infrastructure.security.introspeccion import Introspeccion, IntrospeccionNoDisponible
from estadisticas.interno import app
from tests.infrastructure.api.v1.test_api import miembro, movimiento

cliente = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _ciclo_de_vida():
    """`with cliente`: arranca el lifespan (el motor asíncrono) y usa UN event loop para todas las peticiones."""
    with cliente:
        yield


@pytest.fixture(autouse=True)
def conectado_con_el_certificado_de_gastos_backend():
    """El listener interno (módulo 120), sin su TLS: el TestClient no hace handshake. El mTLS, en test_mtls.py."""
    app.dependency_overrides[cliente_con_certificado] = lambda: "gastos-backend"
    yield
    app.dependency_overrides.pop(cliente_con_certificado, None)


# El de urllib, antes de que la fixture `jwks` (conftest) lo cambie: lo cambia en el módulo urllib.request, que es el
# mismo para PyJWKClient y para la introspección
BUILD_OPENER = urllib.request.build_opener
URL = "/estadisticas/v1/interno/hogares/1/proyeccion"


class IntrospeccionFalsa:
    def __init__(self, respuesta=None, caida=False):
        self.respuesta, self.caida, self.preguntados = respuesta, caida, []

    def activo(self, token):
        self.preguntados.append(token)
        if self.caida:
            raise IntrospeccionNoDisponible("caída")
        return self.respuesta


@pytest.fixture
def introspeccion():
    def con(respuesta=None, caida=False):
        falsa = IntrospeccionFalsa(respuesta, caida)
        app.dependency_overrides[container.introspeccion] = lambda: falsa
        return falsa

    yield con
    app.dependency_overrides.pop(container.introspeccion, None)


def borrar(tk):
    return cliente.delete(URL, headers={"Authorization": f"Bearer {tk}"})


def cuantos(hogar_id=1) -> int:
    with sesion() as s:
        return s.scalar(select(func.count()).select_from(MovimientoModel).where(MovimientoModel.hogar_id == hogar_id))


def test_con_el_token_vivo_borra_el_hogar_y_solo_ese(token_de_servicio, introspeccion, caplog):
    movimiento(1, "2026-10-02", "-90.00")
    movimiento(2, "2026-10-02", "-10.00", hogar_id=2)
    miembro()
    preguntado = introspeccion({"active": True, "client_id": "gastos-backend"})

    r = borrar(tk := token_de_servicio(scope="estadisticas:purgar"))

    assert r.status_code == 200 and r.json() == {"hogar_id": 1, "movimientos": 1, "membresias": 1}
    assert (cuantos(1), cuantos(2)) == (0, 1) and preguntado.preguntados == [tk]
    assert "proyección del hogar 1 borrada por gastos-backend" in caplog.text


def test_revocado_vale_en_local_pero_no_se_borra_nada(token_de_servicio, introspeccion):
    movimiento(1, "2026-10-02", "-90.00")
    introspeccion(None)  # el servidor dice que ya no está activo
    r = borrar(token_de_servicio(scope="estadisticas:purgar"))
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == 'Bearer error="invalid_token"' and cuantos() == 1


def test_sin_poder_preguntar_no_se_hace(token_de_servicio, introspeccion):
    movimiento(1, "2026-10-02", "-90.00")
    introspeccion(caida=True)
    assert borrar(token_de_servicio(scope="estadisticas:purgar")).status_code == 503 and cuantos() == 1


def test_antes_lo_local_un_token_que_no_vale_o_sin_scope_ni_pregunta(token_de_servicio, introspeccion):
    preguntado = introspeccion({"active": True})
    assert borrar(token_de_servicio(scope="estadisticas:informes")).status_code == 403
    assert borrar(token_de_servicio(scope="estadisticas:purgar", aud="https://otro")).status_code == 401
    assert preguntado.preguntados == []  # cada llamada al servidor cuesta: lo que ya se sabe en local, no se pregunta


# ── El adapter, contra un servidor HTTP de verdad ──
@pytest.fixture
def servidor_oauth():
    vistos = []

    class Manejador(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            cuerpo = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
            vistos.append((self.headers["Authorization"], cuerpo["token"][0]))
            respuesta = {"active": cuerpo["token"][0] == "vivo", "client_id": "gastos-backend"}
            datos = json.dumps(respuesta if respuesta["active"] else {"active": False}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(datos)

        def log_message(self, *args):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/api/oauth/introspect/", vistos
    s.shutdown()


@pytest.fixture
def urllib_de_verdad(monkeypatch):
    monkeypatch.setattr(urllib.request, "build_opener", BUILD_OPENER)


def test_el_adapter_pregunta_con_sus_credenciales(servidor_oauth, urllib_de_verdad):
    url, vistos = servidor_oauth
    i = Introspeccion(url, "estadisticas", "su-secreto")
    assert i.activo("vivo") == {"active": True, "client_id": "gastos-backend"} and i.activo("revocado") is None
    assert vistos[0] == ("Basic " + base64.b64encode(b"estadisticas:su-secreto").decode(), "vivo")


def test_sin_servidor_o_sin_url_no_disponible(urllib_de_verdad):
    with pytest.raises(IntrospeccionNoDisponible):
        Introspeccion("http://127.0.0.1:9/introspect/", "estadisticas", "x", timeout=0.5).activo("t")
    with pytest.raises(IntrospeccionNoDisponible, match="OAUTH_INTROSPECCION_URL"):
        Introspeccion("", "estadisticas", "x").activo("t")
