"""El caso de uso con fakes: ni WeasyPrint, ni gRPC, ni reloj de verdad (módulo 118)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.domain.enums.idioma import Idioma
from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException
from maquetador.domain.exceptions.idioma_no_soportado_exception import IdiomaNoSoportadoException
from tests.fakes.datos import datos_de_octubre
from tests.fakes.generador_fake import GeneradorFake
from tests.fakes.reloj_fake import RelojFake

AHORA = datetime(2026, 11, 1, 7, 0, tzinfo=ZoneInfo("Europe/Madrid"))


@pytest.fixture
def generador():
    return GeneradorFake(b"%PDF-1.7 octubre")


@pytest.fixture
def maquetar(generador):
    return MaquetarInformeUseCase(generador=generador, reloj=RelojFake(AHORA))


def test_maqueta_los_datos_en_su_idioma_con_la_hora_del_servicio(maquetar, generador):
    datos = datos_de_octubre()

    pdf = maquetar.ejecutar(MaquetarInformeInputDTO(datos=datos, idioma="en"))

    assert pdf.contenido == b"%PDF-1.7 octubre"
    assert generador.llamadas == [(datos, Idioma.EN, AHORA)]


def test_sin_idioma_en_espanol(maquetar, generador):
    maquetar.ejecutar(MaquetarInformeInputDTO(datos=datos_de_octubre()))
    assert generador.llamadas[0][1] is Idioma.ES


def test_un_idioma_que_no_hay_ni_llega_al_generador(maquetar, generador):
    with pytest.raises(IdiomaNoSoportadoException):
        maquetar.ejecutar(MaquetarInformeInputDTO(datos=datos_de_octubre(), idioma="fr"))
    assert generador.llamadas == []


def test_ejercicio_2_la_hora_del_pie_en_la_zona_que_pide_quien_llama(maquetar, generador):
    """El mismo instante (las 7:00 de Madrid) en Los Ángeles: aún es el 31 de octubre."""
    maquetar.ejecutar(MaquetarInformeInputDTO(datos=datos_de_octubre(), zona_horaria="America/Los_Angeles"))
    generado = generador.llamadas[0][2]
    assert generado == AHORA and (generado.day, generado.hour, generado.tzname()) == (31, 23, "PDT")


@pytest.mark.parametrize("zona", ["Marte/Olympus", "../etc/passwd"])
def test_ejercicio_2_una_zona_que_no_existe_es_un_dato_invalido(maquetar, generador, zona):
    with pytest.raises(DatosInvalidosException, match="IANA"):
        maquetar.ejecutar(MaquetarInformeInputDTO(datos=datos_de_octubre(), zona_horaria=zona))
    assert generador.llamadas == []
