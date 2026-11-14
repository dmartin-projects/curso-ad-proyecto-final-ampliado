"""DetenerImportacionUseCase con los fakes (módulos 79 y 88): soporte cierra una importación parada."""

from datetime import timedelta

import pytest

from core.domain.enums.rol import Rol
from core.domain.exceptions.sin_permiso_exception import SinPermisoException
from importaciones.application.detener_importacion_use_case.dtos.detener_importacion_input_dto import (
    DetenerImportacionInputDTO,
)
from importaciones.domain.enums.estado_importacion import EstadoImportacion
from importaciones.domain.events.importacion_terminada_event import ImportacionTerminadaEvent
from importaciones.domain.exceptions.estado_no_permitido_exception import EstadoNoPermitidoException
from importaciones.tests.fakes.mundo import AHORA, Mundo, actor

E = EstadoImportacion
SOPORTE = actor(Rol.ADMIN)


def quieta(mundo, estado, minutos):
    imp = mundo.importacion(estado)
    mundo.importaciones.actualizado[imp.id] = AHORA - timedelta(minutes=minutos)
    return imp


def test_la_parada_pasa_a_error_auditada_y_se_puede_deshacer():
    mundo = Mundo()
    parada = quieta(mundo, E.IMPORTANDO, 45)

    salida = mundo.detener.ejecutar(DetenerImportacionInputDTO(parada.hogar_id, SOPORTE, parada.id))

    assert salida.estado == E.ERROR
    assert mundo.eventos.publicados == [ImportacionTerminadaEvent(parada.id, "csv", completada=False)]
    [(_, _, pk, _, cambios)] = mundo.auditoria.registros
    assert pk == parada.id and cambios["estado"] == ["importando", "error"]


@pytest.mark.parametrize(("estado", "minutos"), [(E.IMPORTANDO, 5), (E.COMPLETADA, 600)])
def test_una_viva_o_terminada_no_se_toca(estado, minutos):
    mundo = Mundo()
    imp = quieta(mundo, estado, minutos)
    with pytest.raises(EstadoNoPermitidoException):
        mundo.detener.ejecutar(DetenerImportacionInputDTO(imp.hogar_id, SOPORTE, imp.id))
    assert mundo.importaciones.obtener(imp.hogar_id, imp.id).estado == estado
    assert mundo.eventos.publicados == [] and mundo.auditoria.registros == []


def test_un_miembro_no_puede():
    mundo = Mundo()
    imp = quieta(mundo, E.IMPORTANDO, 45)
    with pytest.raises(SinPermisoException):
        mundo.detener.ejecutar(DetenerImportacionInputDTO(imp.hogar_id, actor(Rol.MIEMBRO), imp.id))
