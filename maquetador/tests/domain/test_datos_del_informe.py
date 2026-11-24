"""Los datos del informe se validan al crearse: el maquetador no se fía de quien lo llama (módulo 118)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from maquetador.domain.enums.idioma import Idioma
from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException
from maquetador.domain.exceptions.idioma_no_soportado_exception import IdiomaNoSoportadoException
from maquetador.domain.vo.datos_del_informe import CategoriaDelInforme
from tests.fakes.datos import datos_de_octubre


@pytest.mark.parametrize("color", ["#1e88e5", "#ABCDEF"])
def test_un_color_rrggbb_vale(color):
    assert CategoriaDelInforme("Ocio", color, Decimal("1"), Decimal("100")).color == color


@pytest.mark.parametrize("color", ["red", "#fff", "#1e88e5; background-image: url(http://x)", "#1e88e5\n", ""])
def test_un_color_que_no_es_rrggbb_no_llega_al_css(color):
    """El color acaba en un atributo style: cualquier otra cosa sería CSS de quien llama."""
    with pytest.raises(DatosInvalidosException, match="#rrggbb"):
        CategoriaDelInforme("Ocio", color, Decimal("1"), Decimal("100"))


def test_el_mes_es_su_dia_1():
    datos = datos_de_octubre()
    with pytest.raises(DatosInvalidosException, match="día 1"):
        replace(datos.resumen, mes=date(2026, 10, 15))


@pytest.mark.parametrize("hogar", ["", "   "])
def test_el_informe_lleva_el_nombre_del_hogar(hogar):
    with pytest.raises(DatosInvalidosException, match="nombre del hogar"):
        datos_de_octubre(hogar=hogar)


@pytest.mark.parametrize(("texto", "idioma"), [("es", Idioma.ES), ("en", Idioma.EN), ("", Idioma.ES)])
def test_los_idiomas_que_se_maquetan(texto, idioma):
    assert Idioma.desde(texto) is idioma


def test_otro_idioma_es_un_dato_invalido():
    with pytest.raises(IdiomaNoSoportadoException, match="'fr'") as e:
        Idioma.desde("fr")
    assert isinstance(e.value, DatosInvalidosException)  # por gRPC, INVALID_ARGUMENT como los demás
