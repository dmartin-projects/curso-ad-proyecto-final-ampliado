"""Ejercicio 1 del 123: delegación frente a suplantación (impersonation, RFC 8693 §1.1). Con la suplantación, el
token emitido es indistinguible del de la persona para quien mira `sub` y `act`: no hay `act`."""

import jwt
import pytest

from conftest import UsuarioFactory
from oauth.models import IntercambioDeToken
from oauth.tests.infrastructure.servicio import intercambiar, registrar_backend
from usuarios.application.iniciar_sesion_use_case.dtos.iniciar_sesion_input_dto import IniciarSesionInputDTO
from usuarios.domain.enums.factor import Factor
from usuarios.infrastructure import container as cuentas

pytestmark = pytest.mark.django_db


@pytest.fixture
def subject():
    registrar_backend()
    ana = UsuarioFactory(email="ana@example.com")
    return ana, cuentas.iniciar_sesion().ejecutar(IniciarSesionInputDTO(ana.pk, Factor.CONTRASENA)).tokens.access


def claims(r) -> dict:
    assert r.status_code == 200, r.content
    return jwt.decode(r.json()["access_token"], options={"verify_signature": False})


def test_delegacion_por_defecto(subject):
    ana, token = subject
    c = claims(intercambiar(token))
    assert c["sub"] == str(ana.pk) and c["act"] == {"sub": "gastos-backend"}


def test_suplantacion_sin_act(subject, settings):
    ana, token = subject
    settings.OAUTH_INTERCAMBIO_SUPLANTACION = frozenset({"gastos-backend"})
    c = claims(intercambiar(token))
    # Lo que cambia: sin `act`, para estadísticas no es «gastos-backend por Ana» (EnNombreDe) sino un token de
    # servicio en su propio nombre con sub = "7" y scope gastos:leer, que el resumen rechaza (403, sin
    # estadisticas:informes). Si se aceptara como el de la persona, su auditoría diría «Ana» sin más
    assert c["sub"] == str(ana.pk) and "act" not in c and c["client_id"] == "gastos-backend"
    assert IntercambioDeToken.objects.get().resultado == "concedido"  # el servidor sí lo sabe: su auditoría
