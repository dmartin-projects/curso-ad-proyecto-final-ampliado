"""El caso de uso con fakes: ni WeasyPrint, ni gRPC, ni reloj de verdad (módulo 118)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO
from maquetador.application.maquetar_informe_use_case.maquetar_informe_use_case import MaquetarInformeUseCase
from maquetador.domain.enums.idioma import Idioma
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
