"""VerVistaPreviaUseCase con fakes (módulo 118): los datos del mes, al maquetador, y el PDF de vuelta sin guardarlo."""

from datetime import date

import pytest

from core.domain.enums.rol import Rol
from core.domain.vo.actor import Actor
from core.domain.vo.mes import Mes
from core.tests.fakes.reloj_fake import RelojFake
from informes.application.ver_vista_previa_use_case.dtos.ver_vista_previa_input_dto import VerVistaPreviaInputDTO
from informes.application.ver_vista_previa_use_case.ver_vista_previa_use_case import VerVistaPreviaUseCase
from informes.domain.exceptions.mes_futuro_exception import MesFuturoException
from informes.tests.fakes.datos_del_informe_fake import DatosDelInformeFake
from informes.tests.fakes.maquetador_fake import MaquetadorFake


@pytest.fixture
def maquetador():
    return MaquetadorFake()


@pytest.fixture
def ver(maquetador):
    return VerVistaPreviaUseCase(
        datos=DatosDelInformeFake(), maquetador=maquetador, reloj=RelojFake(date(2026, 10, 15))
    )


def test_basta_con_leer_el_hogar(ver, maquetador):
    pdf = ver.ejecutar(VerVistaPreviaInputDTO(1, Actor(7, Rol.LECTOR), Mes(2026, 10)))

    assert pdf == b"%PDF-1.7 Hogar 1 2026-10"  # lo que devuelve el maquetador, tal cual
    assert [d.hogar for d in maquetador.maquetados] == ["Hogar 1"]


def test_ni_un_mes_futuro(ver, maquetador):
    with pytest.raises(MesFuturoException):
        ver.ejecutar(VerVistaPreviaInputDTO(1, Actor(7, Rol.LECTOR), Mes(2026, 11)))
    assert maquetador.maquetados == []
