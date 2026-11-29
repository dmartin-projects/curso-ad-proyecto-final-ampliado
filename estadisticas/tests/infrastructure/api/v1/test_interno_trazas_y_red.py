"""El endpoint interno continúa la traza de Django y la etiqueta con la identidad (módulo 124): el span de la petición
cuelga del span de cliente de httpx de Django (el traceparent de la cabecera) y lleva client_id, si es en nombre de
alguien y la cadena de act (nunca el token). Y su RED, por camino: rest-m2m o rest-obo según el token."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.app import crear_app_interna
from estadisticas.infrastructure.api.dependencies.cliente_con_certificado import cliente_con_certificado
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.api.v1.test_api import miembro

TRAZA, PADRE = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"
RUTA = "/interno/hogares/{hogar_id}/resumen-informe"  # la plantilla de la ruta en su router (sin /estadisticas/v1)


@pytest.fixture
def cliente(telemetria):
    """Una aplicación interna creada con OpenTelemetry ya activo (instrumentar_api solo instrumenta así)."""
    app = crear_app_interna()
    app.dependency_overrides[cliente_con_certificado] = lambda: "gastos-backend"
    app.dependency_overrides[container.reloj] = lambda: RelojFake(date(2026, 11, 1))
    with TestClient(app) as c:  # con el lifespan: el motor asíncrono
        yield c


def get(cliente, token=None, hogar=1):
    cabeceras = {"traceparent": f"00-{TRAZA}-{PADRE}-01"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    return cliente.get(f"/estadisticas/v1/interno/hogares/{hogar}/resumen-informe", params={"mes": "2026-10"},
                       headers=cabeceras)  # fmt: skip


def servidor(telemetria):
    [span] = [
        s for s in telemetria.spans()
        if f"{s.context.trace_id:032x}" == TRAZA and s.kind.name == "SERVER"
    ]  # fmt: skip
    return span


def test_en_nombre_de_una_persona(cliente, telemetria, nuevas, token_de_servicio):
    miembro(5)
    token = token_de_servicio(sub="5", act={"sub": "gastos-backend", "act": {"sub": "maquetador"}}, scope="gastos:leer")
    assert get(cliente, token).status_code == 200

    span = servidor(telemetria)
    assert f"{span.parent.span_id:016x}" == PADRE  # cuelga de la llamada de Django
    assert span.attributes["gastos.camino"] == "rest-obo" and span.attributes["gastos.identidad.en_nombre_de"]
    assert span.attributes["gastos.identidad.client_id"] == "gastos-backend"
    assert span.attributes["gastos.identidad.act"] == "gastos-backend ← maquetador"
    assert token not in str(span.attributes)
    assert nuevas() == {(("gastos.camino", "rest-obo"), ("gastos.operacion", RUTA), ("resultado", "ok")): 1}


def test_en_su_propio_nombre(cliente, telemetria, nuevas, token_de_servicio):
    assert get(cliente, token_de_servicio()).status_code == 200
    span = servidor(telemetria)
    assert span.attributes["gastos.camino"] == "rest-m2m" and not span.attributes["gastos.identidad.en_nombre_de"]
    assert "gastos.identidad.act" not in span.attributes
    assert nuevas() == {(("gastos.camino", "rest-m2m"), ("gastos.operacion", RUTA), ("resultado", "ok")): 1}


def test_sin_token_cuenta_como_error_de_autenticacion(cliente, nuevas, token_de_servicio):
    miembro(5, hogar_id=1)
    assert get(cliente).status_code == 401
    assert (
        get(cliente, token_de_servicio(sub="6", act={"sub": "gastos-backend"}, scope="gastos:leer")).status_code == 404
    )
    assert nuevas() == {
        (("error.type", "401"), ("gastos.camino", "rest"), ("gastos.operacion", RUTA), ("resultado", "error")): 1,
        (("error.type", "404"), ("gastos.camino", "rest-obo"), ("gastos.operacion", RUTA), ("resultado", "error")): 1,
    }
