"""El resumen del informe EN NOMBRE de una persona (módulo 123): un token de token exchange (RFC 8693) con `sub` = la
persona y `act` = el servicio que actúa por ella. Estadísticas aplica la regla de siempre (es miembro del hogar), mira
solo el actor de fuera y registra la cadena de `act` en la auditoría. Y los ataques: otro hogar, otro actor, el scope
de servicio, una sesión cerrada, un token para otro servicio, un `act` mal formado…"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from estadisticas.infrastructure import container
from estadisticas.infrastructure.api.dependencies.cliente_con_certificado import cliente_con_certificado
from estadisticas.infrastructure.api.dependencies.servicio_actual import servicio_con
from estadisticas.infrastructure.database.models.sesion_cerrada_model import SesionCerradaModel
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import sesion
from estadisticas.infrastructure.security.token_de_servicio import Servicio
from estadisticas.interno import app
from tests.fakes.reloj_fake import RelojFake
from tests.infrastructure.api.v1.test_api import miembro, movimiento

cliente = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _ciclo_de_vida():
    """`with cliente`: arranca el lifespan (el motor asíncrono) y usa UN event loop para todas las peticiones."""
    with cliente:
        yield


URL = "/estadisticas/v1/interno/hogares/{hogar}/resumen-informe"
ANA, LUIS = 5, 6


@pytest.fixture(autouse=True)
def conectado_con_el_certificado_de_gastos_backend():
    app.dependency_overrides[cliente_con_certificado] = lambda: "gastos-backend"
    app.dependency_overrides[container.reloj] = lambda: RelojFake(date(2026, 11, 1))
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def en_nombre_de(token_de_servicio):
    """en_nombre_de(persona) → el JWT de un token exchange, como lo emite el authorization server de Django."""

    def _token(persona=ANA, *, act=None, scope="gastos:leer", **cambios):
        act = {"sub": "gastos-backend"} if act is None else act
        return token_de_servicio(sub=str(persona), act=act, scope=scope, **cambios)

    return _token


def get(tk, hogar=1):
    return cliente.get(URL.format(hogar=hogar), params={"mes": "2026-10"}, headers={"Authorization": f"Bearer {tk}"})


def test_una_persona_del_hogar_lo_lee_a_traves_de_gastos_backend(en_nombre_de, caplog):
    miembro(ANA)
    movimiento(1, "2026-10-02", "-90.00")
    with caplog.at_level(logging.INFO, logger="estadisticas.auditoria"):
        r = get(en_nombre_de(ANA))
    assert r.status_code == 200, r.text
    assert r.json()["tendencia"][5]["gastos"] == "90.00"
    linea = "resumen-informe hogar=1 mes=2026-10 por gastos-backend por el usuario 5 (act gastos-backend) (jti j-1)"
    assert linea in caplog.text


def test_una_persona_de_otro_hogar_no(en_nombre_de):
    miembro(ANA, hogar_id=1)
    miembro(LUIS, hogar_id=2)
    assert get(en_nombre_de(LUIS), hogar=1).status_code == 404  # como hogar_permitido: ni se sabe si existe
    assert get(en_nombre_de(LUIS), hogar=2).status_code == 200


def test_el_token_de_servicio_sigue_sin_mirar_la_membresia(token_de_servicio):
    assert get(token_de_servicio(), hogar=99).status_code == 200  # el día 1: trusted subsystem


def test_en_nombre_de_alguien_no_vale_el_scope_de_servicio(en_nombre_de):
    miembro(ANA)
    r = get(en_nombre_de(ANA, scope="estadisticas:informes"))
    assert r.status_code == 403
    assert r.headers["WWW-Authenticate"] == 'Bearer error="insufficient_scope", scope="gastos:leer"'


def test_y_el_de_la_persona_no_vale_sin_act(token_de_servicio):
    """Sin `act`, el token es de gastos-backend en su propio nombre: con gastos:leer no tiene el scope de servicio."""
    assert get(token_de_servicio(scope="gastos:leer")).status_code == 403


def test_un_actor_que_no_es_de_los_permitidos(en_nombre_de):
    miembro(ANA)
    assert get(en_nombre_de(ANA, act={"sub": "maquetador"})).status_code == 403


def test_act_anidado_solo_cuenta_el_de_fuera(en_nombre_de, caplog):
    """RFC 8693 §4.1: el `act` de fuera es quien actúa AHORA; los de dentro, quién actuó antes (solo informativos)."""
    miembro(ANA)
    # gastos-backend actúa por el maquetador, que actuaba por Ana: decide gastos-backend (permitido)
    with caplog.at_level(logging.INFO, logger="estadisticas.auditoria"):
        r = get(en_nombre_de(ANA, act={"sub": "gastos-backend", "act": {"sub": "maquetador"}}))
    assert r.status_code == 200
    assert "(act gastos-backend ← maquetador)" in caplog.text
    # y al revés: el maquetador actúa por gastos-backend, que actuaba por Ana. Que gastos-backend esté dentro no basta
    assert get(en_nombre_de(ANA, act={"sub": "maquetador", "act": {"sub": "gastos-backend"}})).status_code == 403


def test_una_sesion_cerrada_corta_tambien_lo_intercambiado(en_nombre_de):
    miembro(ANA)
    assert get(en_nombre_de(ANA, sid="sesion-1")).status_code == 200
    with sesion() as s, s.begin():  # lo que guarda el consumidor al leer gastos.sesiones (con la Session síncrona)
        s.add(SesionCerradaModel(sid="sesion-1", hasta=datetime.now(UTC) + timedelta(minutes=10)))
    r = get(en_nombre_de(ANA, sid="sesion-1"))
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == 'Bearer error="invalid_token"'
    assert get(en_nombre_de(ANA, sid="sesion-2")).status_code == 200  # las demás sesiones, igual


@pytest.mark.parametrize(
    "cambios",
    [
        {"aud": "https://maquetador.gastos.internal"},  # un token delegado para otro servicio
        {"act": "gastos-backend"},  # act tiene que ser un objeto
        {"act": {"sub": ""}},
        {"act": {"client_id": "gastos-backend"}},
        {"act": {"sub": "gastos-backend", "act": "maquetador"}},
        {"vida": -60},
        {"alg": "none"},
        {"typ": "JWT"},
    ],
)
def test_401_tokens_delegados_que_no_valen(en_nombre_de, cambios):
    miembro(ANA)
    assert get(en_nombre_de(ANA, **cambios)).status_code == 401


def test_sin_persona_en_sub(en_nombre_de):
    assert get(en_nombre_de("gastos-backend")).status_code == 401


def test_un_token_delegado_no_abre_los_endpoints_de_servicio(en_nombre_de, token_de_servicio):
    """servicio_con: un endpoint de un servicio en su propio nombre (como el de purgar una proyección, el ejercicio 1
    del 119). Aquí, uno de usar y tirar: la regla no depende de qué endpoints internos tengas."""
    de_servicio = FastAPI()

    @de_servicio.get("/de-servicio")
    def solo_servicios(servicio: Annotated[Servicio, Depends(servicio_con("estadisticas:informes"))]):
        return {"client_id": servicio.client_id}

    def con(token):
        return TestClient(de_servicio).get("/de-servicio", headers={"Authorization": f"Bearer {token}"})

    assert con(token_de_servicio()).json() == {"client_id": "gastos-backend"}
    r = con(en_nombre_de(ANA, scope="estadisticas:informes"))  # el mismo scope, pero en nombre de Ana
    assert r.status_code == 403 and r.json()["detail"] == "Aquí solo vale un servicio en su propio nombre"


def test_ni_los_de_las_personas(en_nombre_de):
    from estadisticas.api import app as publica

    miembro(ANA)
    r = TestClient(publica).get(
        "/estadisticas/v1/hogares/1/tendencia", headers={"Authorization": f"Bearer {en_nombre_de(ANA)}"}
    )
    assert r.status_code == 401  # otro emisor, otra clave, otra audiencia: no es el JWT de la SPA
