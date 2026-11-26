"""Django pidiendo un token EN NOMBRE de una persona (módulo 123): el token exchange contra el authorization server de
verdad (sin red), sin caché, y su httpx.Auth sin reintentos."""

import httpx
import jwt
import pytest

from conftest import UsuarioFactory
from core.domain.enums.tipo_de_token import TipoDeToken
from core.domain.exceptions.token_de_servicio_rechazado_exception import TokenDeServicioRechazadoException
from core.domain.vo.credencial_de_persona import CredencialDePersona
from core.infrastructure.identidad import fabrica
from core.infrastructure.identidad.auth_delegada import AuthDelegada
from usuarios.application.cerrar_todas_las_sesiones_use_case.dtos.cerrar_todas_las_sesiones_input_dto import (
    CerrarTodasLasSesionesInputDTO,
)
from usuarios.application.iniciar_sesion_use_case.dtos.iniciar_sesion_input_dto import IniciarSesionInputDTO
from usuarios.domain.enums.factor import Factor
from usuarios.infrastructure import container as cuentas

pytestmark = pytest.mark.django_db
ESTADISTICAS = "https://estadisticas.gastos.internal"
LEER = frozenset({"gastos:leer"})


@pytest.fixture
def ana(gastos_backend):
    usuario = UsuarioFactory(email="ana@example.com")
    acceso = cuentas.iniciar_sesion().ejecutar(IniciarSesionInputDTO(usuario.pk, Factor.CONTRASENA)).tokens.access
    return usuario, CredencialDePersona(acceso, TipoDeToken.JWT)


def test_un_token_en_nombre_de_la_persona_y_sin_cache(ana):
    usuario, persona = ana
    tokens = fabrica.tokens_delegados()
    uno, otro = tokens.en_nombre_de(persona, ESTADISTICAS, LEER), tokens.en_nombre_de(persona, ESTADISTICAS, LEER)
    assert uno != otro  # uno por petición: ninguno sobrevive a la suya
    claims = jwt.decode(uno, options={"verify_signature": False})
    assert claims["sub"] == str(usuario.pk) and claims["act"] == {"sub": "gastos-backend"}
    assert claims["aud"] == ESTADISTICAS and claims["scope"] == "gastos:leer"


def test_con_la_sesion_cerrada_el_servidor_dice_que_no(ana):
    usuario, persona = ana
    cuentas.cerrar_todas_las_sesiones().ejecutar(CerrarTodasLasSesionesInputDTO(usuario.pk))
    with pytest.raises(TokenDeServicioRechazadoException, match="invalid_request"):
        fabrica.tokens_delegados().en_nombre_de(persona, ESTADISTICAS, LEER)


def test_el_token_de_la_persona_no_se_ve_en_un_repr(ana):
    _, persona = ana
    assert persona.token not in repr(persona) and "JWT" in repr(persona)


class Delegados:
    def __init__(self):
        self.n = 0

    def en_nombre_de(self, persona, audiencia, scopes):
        self.n += 1
        return f"delegado-{self.n}"


def test_auth_delegada_pone_el_token_y_no_repite_un_401():
    delegados, vistas = Delegados(), []

    def servicio(peticion):
        vistas.append(peticion.headers["Authorization"])
        return httpx.Response(401, headers={"WWW-Authenticate": 'Bearer error="invalid_token"'})

    auth = AuthDelegada(delegados, CredencialDePersona("eyJ…", TipoDeToken.JWT), ESTADISTICAS, LEER)
    with httpx.Client(transport=httpx.MockTransport(servicio), auth=auth) as http:
        assert http.get("https://estadisticas.test/x").status_code == 401
    assert vistas == ["Bearer delegado-1"] and delegados.n == 1  # el mismo token de partida daría lo mismo
