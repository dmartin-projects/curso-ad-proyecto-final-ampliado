"""Revisión del 100b: los privados de quien sale del hogar (o borra su cuenta) no se quedan para siempre."""

import pytest

from asistente.application.borrar_privados_de_quien_se_va_use_case.borrar_privados_de_quien_se_va_use_case import (
    BorrarPrivadosDeQuienSeVaUseCase,
)
from asistente.application.borrar_privados_de_quien_se_va_use_case.dtos.borrar_privados_de_quien_se_va_input_dto import (
    BorrarPrivadosDeQuienSeVaInputDTO,
)
from asistente.domain.read_models.hogar_del_usuario import HogarDelUsuario
from asistente.tests.documentos.casa_con_documentos import ANA, HOGAR, LUIS, CasaConDocumentos
from asistente.tests.fakes.membresias_fake import MembresiasFake
from core.domain.enums.rol import Rol


@pytest.fixture
def casa():
    casa = CasaConDocumentos()
    casa.membresias = MembresiasFake(
        {(ANA, HOGAR): HogarDelUsuario(HOGAR, "Casa", "EUR", "Europe/Madrid", Rol.ADMIN.value)}
    )  # Luis ya no está
    casa.purgar = BorrarPrivadosDeQuienSeVaUseCase(
        documentos=casa.documentos, indice=casa.indice, almacen=casa.almacen, membresias=casa.membresias, uow=casa.uow
    )
    return casa


def test_al_salir_se_borran_sus_privados_y_se_quedan_los_del_hogar(casa):
    privado = casa.subir_e_indexar(LUIS, "Mi nómina de octubre: " + "x" * 50, privado=True)
    compartido = casa.subir_e_indexar(LUIS, "Contrato de la luz: " + "y" * 50)
    de_ana = casa.subir_e_indexar(ANA, "El seguro de vida de Ana: " + "z" * 50, privado=True)
    ruta = casa.documentos.documentos[privado].ruta

    assert casa.purgar.ejecutar(BorrarPrivadosDeQuienSeVaInputDTO(LUIS)) == 1
    assert set(casa.documentos.documentos) == {compartido, de_ana}
    assert ruta not in casa.almacen.archivos and not [
        f for f in casa.indice.trozos.values() if f["trozo"].documento_id == privado
    ]


def test_quien_sigue_en_el_hogar_conserva_los_suyos_y_si_borra_la_cuenta_no(casa):
    de_ana = casa.subir_e_indexar(ANA, "El seguro de vida de Ana: " + "z" * 50, privado=True)
    assert casa.purgar.ejecutar(BorrarPrivadosDeQuienSeVaInputDTO(ANA)) == 0
    assert casa.purgar.ejecutar(BorrarPrivadosDeQuienSeVaInputDTO(ANA, cuenta_borrada=True)) == 1
    assert de_ana not in casa.documentos.documentos
