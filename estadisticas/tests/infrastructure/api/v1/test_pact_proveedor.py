"""Estadísticas cumple el contrato que escribe Django (módulo 119): Pact, lado del proveedor.

El contrato es contratos/pacts/gastos-backend-estadisticas.json (lo genera el test del consumidor,
backend/informes/tests/contratos/). Aquí se arranca la API DE VERDAD (uvicorn, en un puerto libre, con su base de datos
de los tests) y el verifier de Pact le repite cada petición del contrato y compara la respuesta con los matchers. Antes
de cada una, el «provider state» (`given(...)`) deja la base de datos como esa interacción espera.

El token no va en el contrato (caduca, y es de quien lo emite): el verifier pone uno de verdad para estadísticas en la
cabecera Authorization de cada petición, firmado con la clave del authorization server de los tests. Desde el 120, la
app del listener interno (estadisticas.interno) sin su TLS: el contrato es el HTTP; el mTLS, en test_mtls.py."""

import socket
import threading
import time
from datetime import date
from pathlib import Path

import pytest
import uvicorn
from pact import Verifier
from sqlalchemy import text

from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.dependencies.cliente_con_certificado import cliente_con_certificado
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import motor
from estadisticas.interno import app
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.api.v1.test_api import movimiento

PACT = Path(__file__).parents[5] / "contratos" / "pacts" / "gastos-backend-estadisticas.json"


@pytest.fixture
def api():
    """La API de verdad en un puerto libre, con «hoy» el 1 de noviembre de 2026 (el día del informe de octubre)."""
    app.dependency_overrides[container.reloj] = lambda: RelojFake(date(2026, 11, 1))
    app.dependency_overrides[cliente_con_certificado] = lambda: "gastos-backend"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning"))
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    while not servidor.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{puerto}"
    servidor.should_exit = True
    hilo.join(5)
    app.dependency_overrides.pop(container.reloj, None)
    app.dependency_overrides.pop(cliente_con_certificado, None)


def vaciar():
    with motor().begin() as c:
        c.execute(text("TRUNCATE movimientos, membresias, progreso, sesiones_cerradas, versiones_borradas"))


def con_gastos_en_octubre(*args, **kwargs):
    vaciar()
    movimiento(1, "2026-10-02", "-90.00", hogar_id=7)  # viernes
    movimiento(2, "2026-10-05", "-20.00", hogar_id=7)  # lunes
    movimiento(3, "2026-09-10", "2000.00", hogar_id=7)


def sin_movimientos(*args, **kwargs):
    vaciar()


@pytest.mark.skipif(not PACT.exists(), reason="sin el contrato: lo escribe el test del consumidor (backend)")
def test_estadisticas_cumple_el_contrato_de_gastos_backend(api, token_de_servicio):
    verifier = (
        Verifier("estadisticas", host="127.0.0.1")
        .add_transport(url=api)
        .add_source(PACT)
        .state_handler(
            {
                "el hogar 7 tiene gastos en octubre de 2026": con_gastos_en_octubre,
                "el hogar 8 no tiene movimientos": sin_movimientos,
            },
            teardown=False,
        )
        .add_custom_header("Authorization", f"Bearer {token_de_servicio()}")
    )
    verifier.verify()  # lanza si alguna interacción no cumple (y dice cuál y por qué)
