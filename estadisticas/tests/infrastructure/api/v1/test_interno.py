"""Los endpoints internos (módulo 119): solo para servicios, con un JWT de servicio (RFC 9068) del authorization
server de Django. Los ataques del 90, en este lado: alg=none, un ID token (typ), otra audiencia, el JWT de la SPA,
scope insuficiente… Y la auditoría: quién pidió qué."""

import logging
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.dependencies.cliente_con_certificado import cliente_con_certificado
from estadisticas.interno import app
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.api.v1.test_api import movimiento
from tests.infrastructure.conftest import _par_de_claves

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


URL = "/estadisticas/v1/interno/hogares/1/resumen-informe"


@pytest.fixture(autouse=True)
def hoy():
    app.dependency_overrides[container.reloj] = lambda: RelojFake(date(2026, 11, 1))
    yield
    app.dependency_overrides.pop(container.reloj, None)


def get(tk=None, mes="2026-10"):
    return cliente.get(URL, params={"mes": mes}, headers={"Authorization": f"Bearer {tk}"} if tk else {})


def test_el_resumen_del_mes_para_gastos_backend(token_de_servicio, caplog):
    movimiento(1, "2026-10-02", "-90.00")  # viernes
    movimiento(2, "2026-10-05", "-20.00")  # lunes
    movimiento(3, "2026-09-10", "1500.00")

    with caplog.at_level(logging.INFO, logger="estadisticas.auditoria"):
        r = get(token_de_servicio())

    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["mes"] == "2026-10" and [m["mes"] for m in cuerpo["tendencia"]] == [
        "2026-05",
        "2026-06",
        "2026-07",
        "2026-08",
        "2026-09",
        "2026-10",
    ]
    assert cuerpo["tendencia"][4]["ingresos"] == "1500.00" and cuerpo["tendencia"][5]["gastos"] == "110.00"
    assert cuerpo["dia_de_mas_gasto"] == {"dia": 5, "gasto_medio": "18.00"}  # 90 € entre los 5 viernes de octubre
    assert "resumen-informe hogar=1 mes=2026-10 por gastos-backend (jti j-1)" in caplog.text
    assert token_de_servicio()[:20] not in caplog.text  # el token, nunca en el log


def test_un_mes_sin_nada(token_de_servicio):
    cuerpo = get(token_de_servicio()).json()
    assert cuerpo["dia_de_mas_gasto"] is None and all(
        m["gastos"] == "0" or Decimal(m["gastos"]) == 0 for m in cuerpo["tendencia"]
    )


def test_un_mes_mal_formado_es_422(token_de_servicio):
    assert get(token_de_servicio(), mes="2026-1").status_code == 422


@pytest.mark.parametrize(
    "caso",
    [
        "sin_token",
        "alg_none",
        "id_token",
        "otra_audiencia",
        "otro_emisor",
        "caducado",
        "otra_clave",
        "kid_desconocido",
        "jwt_de_la_spa",
        "sin_client_id",
    ],
)
def test_401_invalid_token(token_de_servicio, token, caso):
    tk = {
        "sin_token": None,
        "alg_none": token_de_servicio(alg="none"),
        "id_token": token_de_servicio(typ="JWT"),  # firmado con la misma clave, pero no es un access token
        "otra_audiencia": token_de_servicio(aud="https://maquetador.gastos.internal"),
        "otro_emisor": token_de_servicio(iss="https://otro.example.com/oauth"),
        "caducado": token_de_servicio(vida=-60),
        "otra_clave": token_de_servicio(clave=_par_de_claves()[0]),  # el kid bueno, la firma de otra
        "kid_desconocido": token_de_servicio(kid="inventado"),
        "jwt_de_la_spa": token(5),  # el de una persona: otro emisor, otra audiencia y sin typ at+jwt
        "sin_client_id": token_de_servicio(client_id=None),
    }[caso]
    r = get(tk)
    assert r.status_code == 401
    if tk is not None:
        assert r.headers["WWW-Authenticate"] == 'Bearer error="invalid_token"'  # el cliente sabe que pida otro


def test_403_sin_el_scope(token_de_servicio):
    r = get(token_de_servicio(scope="maquetador:maquetar"))
    assert r.status_code == 403
    assert r.headers["WWW-Authenticate"] == 'Bearer error="insufficient_scope", scope="estadisticas:informes"'


def test_503_si_no_se_puede_comprobar(token_de_servicio, jwks):
    jwks.caido = True
    assert get(token_de_servicio()).status_code == 503


def test_el_token_de_servicio_no_abre_los_endpoints_de_las_personas(token_de_servicio):
    from estadisticas.api import app as publica

    r = TestClient(publica).get(
        "/estadisticas/v1/hogares/1/tendencia", headers={"Authorization": f"Bearer {token_de_servicio()}"}
    )
    assert r.status_code == 401
