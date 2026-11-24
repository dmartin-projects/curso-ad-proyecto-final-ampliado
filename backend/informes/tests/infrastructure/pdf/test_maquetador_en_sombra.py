"""Ejercicio 1 del módulo 118: el modo sombra. Vale el PDF del principal; el de la sombra solo se compara."""

import logging
from dataclasses import replace

import pytest

from core.domain.vo.mes import Mes
from informes.application.ports.i_maquetador import IMaquetador
from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure import container
from informes.infrastructure.pdf.maquetador_en_sombra import MaquetadorEnSombra, texto
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint
from informes.tests.fakes.datos_del_informe_fake import DatosDelInformeFake

DATOS = DatosDelInformeFake().del_mes(1, Mes(2026, 10))


class Sombra(IMaquetador):
    """La sombra: un PDF de verdad, de los datos que se le pidan (o un fallo)."""

    def __init__(self, hogar: str | None = None, *, falla: Exception | None = None):
        self.hogar, self.falla, self.llamadas = hogar, falla, 0

    def pdf(self, datos, idioma=None):
        self.llamadas += 1
        if self.falla:
            raise self.falla
        return MaquetadorWeasyPrint().pdf(replace(datos, hogar=self.hogar or datos.hogar), idioma)


@pytest.fixture
def principal():
    return MaquetadorWeasyPrint()


def test_si_dicen_lo_mismo_no_hay_nada_que_contar(principal, caplog, time_machine):
    time_machine.move_to("2026-11-01 07:00+01:00", tick=False)  # el pie («Generado el …»), igual en los dos
    sombra = Sombra()
    pdf = MaquetadorEnSombra(principal, sombra).pdf(DATOS)
    assert pdf.startswith(b"%PDF-") and sombra.llamadas == 1
    assert "Modo sombra" not in caplog.text


def test_si_la_sombra_dice_otra_cosa_se_registra_y_vale_el_principal(principal, caplog, time_machine):
    time_machine.move_to("2026-11-01 07:00+01:00", tick=False)
    caplog.set_level(logging.WARNING)

    pdf = MaquetadorEnSombra(principal, Sombra(hogar="Otro hogar")).pdf(DATOS)

    assert "Hogar 1 · Octubre 2026" in texto(pdf)  # el del principal
    assert "el PDF del maquetador dice otra cosa" in caplog.text
    assert "-Hogar 1 · Octubre 2026" in caplog.text and "+Otro hogar · Octubre 2026" in caplog.text  # solo lo distinto


def test_si_la_sombra_falla_no_pasa_nada(principal, caplog):
    sombra = Sombra(falla=MaquetadorNoDisponibleException("localhost:50051: UNAVAILABLE"))
    assert MaquetadorEnSombra(principal, sombra).pdf(DATOS).startswith(b"%PDF-")
    assert "la sombra ha fallado" in caplog.text


def test_con_muestreo_solo_una_parte(principal):
    sombra = Sombra()
    for _ in range(3):
        MaquetadorEnSombra(principal, sombra, muestreo=0.0).pdf(DATOS)
    assert sombra.llamadas == 0


def test_en_el_worker_si_en_la_vista_previa_no(settings):
    settings.INFORMES_MAQUETADOR = "sombra"
    assert isinstance(container.generar_informe().maquetador, MaquetadorEnSombra)
    assert isinstance(container.ver_vista_previa().maquetador, MaquetadorWeasyPrint)  # hay alguien esperando
