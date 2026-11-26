"""Ejercicio 2 del 123: reducir el scope al cambiar (down-scoping). Se puede pedir menos que el token de partida, y el
emitido lleva solo lo pedido; pedir más que el de partida es invalid_scope, aunque la política lo permitiera."""

import jwt
import pytest

from conftest import UsuarioFactory
from oauth.tests.infrastructure.flujo import registrar, tokens
from oauth.tests.infrastructure.servicio import ACCESS_TOKEN, ESTADISTICAS, JWT, intercambiar, registrar_backend
from usuarios.application.iniciar_sesion_use_case.dtos.iniciar_sesion_input_dto import IniciarSesionInputDTO
from usuarios.domain.enums.factor import Factor
from usuarios.infrastructure import container as cuentas

pytestmark = pytest.mark.django_db
AMBOS = frozenset({"gastos:leer", "gastos:escribir"})


@pytest.fixture
def ana():
    registrar_backend(intercambios={ESTADISTICAS: AMBOS})  # una política más ancha que la de producción
    registrar()
    return UsuarioFactory(email="ana@example.com")


def scope(r) -> str:
    assert r.status_code == 200, r.content
    return jwt.decode(r.json()["access_token"], options={"verify_signature": False})["scope"]


def test_menos_que_el_de_partida(ana):
    escribir = tokens(ana, scope="openid gastos:escribir")["access_token"]
    assert scope(intercambiar(escribir, ACCESS_TOKEN, scope="gastos:leer")) == "gastos:leer"
    assert scope(intercambiar(escribir, ACCESS_TOKEN, scope="gastos:leer gastos:escribir")) == (
        "gastos:escribir gastos:leer"  # el de partida ya los tenía (escribir incluye leer)
    )


def test_mas_que_el_de_partida_no(ana):
    leer = tokens(ana, scope="openid gastos:leer")["access_token"]
    r = intercambiar(leer, ACCESS_TOKEN, scope="gastos:escribir")
    assert r.status_code == 400 and r.json()["error"] == "invalid_scope"
    assert intercambiar(leer, ACCESS_TOKEN, scope="gastos:leer gastos:escribir").json()["error"] == "invalid_scope"


def test_la_spa_puede_pedir_lo_minimo(ana):
    spa = cuentas.iniciar_sesion().ejecutar(IniciarSesionInputDTO(ana.pk, Factor.CONTRASENA)).tokens.access
    assert scope(intercambiar(spa, JWT, scope="gastos:leer")) == "gastos:leer"
