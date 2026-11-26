"""El listener interno con mTLS (módulo 120), de verdad: uvicorn con su configuración (estadisticas.interno) en
un puerto libre, y clientes httpx con cada certificado. Sin certificado, de otra CA, caducado o el del propio
servidor (solo serverAuth): el handshake no termina y la petición ni llega. Uno válido de otro servicio: 403 aunque
el token sea bueno. El de gastos-backend con su token: 200. Y la API pública no tiene las rutas internas."""

import socket
import ssl
import threading
import time
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from estadisticas.ajustes import ajustes
from estadisticas.api import app as publica
from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.tls.protocolo_con_certificado import extension_tls
from estadisticas.interno import app, configuracion
from tests import pki
from tests.fakes.reloj_fake import RelojFake

RUTA = "/estadisticas/v1/interno/hogares/1/resumen-informe?mes=2026-10"


@pytest.fixture(scope="module")
def certificados(tmp_path_factory):
    return pki.crear(tmp_path_factory.mktemp("pki"))


@pytest.fixture
def interno(certificados, monkeypatch):
    """La URL del listener interno de verdad, con el certificado del servidor de la PKI de los tests."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    monkeypatch.setattr(ajustes(), "interno_tls_dir", certificados["estadisticas"])
    llegadas = []  # cada petición que llega a un endpoint (el reloj lo pide el use case)
    app.dependency_overrides[container.reloj] = lambda: llegadas.append(1) or RelojFake(date(2026, 11, 1))
    servidor = uvicorn.Server(configuracion(port=puerto, log_level="warning"))
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    while not servidor.started:
        time.sleep(0.05)
    yield SimpleNamespace(url=f"https://localhost:{puerto}", llegadas=llegadas)
    servidor.should_exit = True
    hilo.join(5)
    app.dependency_overrides.pop(container.reloj, None)


def cliente(certificados, nombre: str | None) -> httpx.Client:
    """Confía en la CA de los tests; con el certificado de `nombre` (o sin ninguno)."""
    contexto = ssl.create_default_context(cafile=certificados["estadisticas"] / "ca.crt")
    if nombre is not None:
        d = certificados[nombre]
        contexto.load_cert_chain(d / "tls.crt", d / "tls.key")
    return httpx.Client(verify=contexto, timeout=5)


@pytest.mark.parametrize("nombre", [None, "otra-ca", "caducado", "el-del-servidor"])
def test_sin_un_certificado_de_cliente_que_valga_ni_llega_la_peticion(interno, certificados, nombre, token_de_servicio):
    with cliente(certificados, nombre) as http, pytest.raises(httpx.TransportError) as e:
        http.get(interno.url + RUTA, headers={"Authorization": f"Bearer {token_de_servicio()}"})
    # TLS 1.3: el servidor rechaza el certificado después de que el cliente termine su parte del handshake, así que el
    # cliente no lo ve al conectar sino al leer la respuesta: una conexión cortada, sin más explicación
    assert isinstance(e.value, (httpx.RemoteProtocolError, httpx.ReadError)), repr(e.value)
    assert interno.llegadas == []


def test_un_certificado_valido_de_otro_servicio_403(interno, certificados, token_de_servicio):
    with cliente(certificados, "otro-servicio") as http:
        r = http.get(interno.url + RUTA, headers={"Authorization": f"Bearer {token_de_servicio()}"})
    assert interno.llegadas == []
    assert r.status_code == 403 and r.json() == {"detail": "El certificado no es de un cliente permitido"}


def test_con_el_de_gastos_backend_y_su_token_200(interno, certificados, token_de_servicio):
    with cliente(certificados, "backend") as http:
        r = http.get(interno.url + RUTA, headers={"Authorization": f"Bearer {token_de_servicio()}"})
    assert r.status_code == 200 and r.json()["mes"] == "2026-10"


def test_el_certificado_no_sustituye_al_token(interno, certificados):
    with cliente(certificados, "backend") as http:
        r = http.get(interno.url + RUTA)
    assert r.status_code == 401 and r.json() == {"detail": "Falta el token de servicio"}


def test_sin_tls_no_hay_http(interno):
    with pytest.raises(httpx.TransportError):
        httpx.get(interno.url.replace("https://", "http://") + RUTA, timeout=5)


def test_la_api_publica_no_tiene_las_rutas_internas(token_de_servicio):
    r = TestClient(publica).get(RUTA, headers={"Authorization": f"Bearer {token_de_servicio()}"})
    assert r.status_code == 404


def test_sin_su_directorio_de_tls_el_listener_no_arranca(monkeypatch, tmp_path):
    monkeypatch.setattr(ajustes(), "interno_tls_dir", None)
    with pytest.raises(SystemExit, match="INTERNO_TLS_DIR"):
        configuracion()
    monkeypatch.setattr(ajustes(), "interno_tls_dir", tmp_path)
    with pytest.raises(SystemExit, match="faltan ca.crt, tls.crt, tls.key"):
        configuracion()


def test_sin_tls_no_hay_extension():
    assert extension_tls(None) is None
