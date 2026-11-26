"""La política de token exchange (módulo 123), sin Django: denegado por defecto, una audiencia de la tabla, y nunca
más scopes que los de la persona."""

import pytest

from oauth.domain.bo.cliente_nuevo import ClienteNuevo
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.domain.exceptions.intercambio_denegado_exception import IntercambioDenegadoException
from oauth.domain.exceptions.intercambio_no_valido_exception import IntercambioNoValidoException
from oauth.domain.exceptions.scopes_no_validos_exception import ScopesNoValidosException
from oauth.domain.services.intercambio import exigir_audiencia, scopes_concedidos, scopes_del_sujeto, validar_politica

E = "https://estadisticas.gastos.internal"
POLITICA = {E: frozenset({"gastos:leer"})}


def error(funcion, *args) -> str:
    with pytest.raises(IntercambioDenegadoException) as e:
        funcion(*args)
    return e.value.error


def test_denegado_por_defecto():
    assert error(exigir_audiencia, {}, E) == "unauthorized_client"
    assert error(exigir_audiencia, POLITICA, "https://maquetador.gastos.internal") == "invalid_target"
    exigir_audiencia(POLITICA, E)


def test_los_scopes_del_sujeto():
    assert scopes_del_sujeto(None) == {"gastos:leer", "gastos:escribir"}  # la SPA: la propia persona
    assert scopes_del_sujeto(frozenset({"openid", "gastos:escribir"})) == {"gastos:leer", "gastos:escribir"}
    assert scopes_del_sujeto(frozenset({"openid", "email"})) == frozenset()


def test_iguales_o_menos_nunca_mas():
    leer = frozenset({"gastos:leer"})
    assert scopes_concedidos(POLITICA, E, leer, scopes_del_sujeto(None)) == leer
    assert error(scopes_concedidos, POLITICA, E, frozenset(), scopes_del_sujeto(None)) == "invalid_scope"
    assert error(scopes_concedidos, POLITICA, E, frozenset({"gastos:escribir"}), scopes_del_sujeto(None)) == (
        "invalid_scope"
    )
    assert error(scopes_concedidos, POLITICA, E, leer, frozenset()) == "invalid_scope"


def test_la_politica_solo_con_scopes_de_la_api_y_audiencias_validas():
    assert validar_politica({"HTTPS://Estadisticas.gastos.internal/": ["gastos:leer"]}) == POLITICA
    for mala in (
        {E: ["estadisticas:informes"]},  # un scope de servicio: en nombre de alguien no
        {E: []},
        {"urn:gastos:estadisticas": ["gastos:leer"]},
        {E: ["gastos:leer"], E + "/": ["gastos:leer"]},
    ):
        with pytest.raises(IntercambioNoValidoException):
            validar_politica(mala)


def test_solo_un_cliente_de_servicio_tiene_politica():
    servicio = ClienteNuevo(
        "Backend", TipoCliente.SERVICIO, frozenset({"estadisticas:informes"}), intercambios=POLITICA
    )
    assert servicio.intercambios == POLITICA
    with pytest.raises(ScopesNoValidosException):
        ClienteNuevo(
            "CLI", TipoCliente.NATIVA, frozenset({"openid"}), ("http://127.0.0.1/callback",), intercambios=POLITICA
        )
