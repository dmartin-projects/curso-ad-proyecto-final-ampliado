"""ModificarMovimientoUseCase con los fakes (módulo 87)."""

from datetime import date
from decimal import Decimal

import pytest

from core.domain.enums.accion import Accion
from core.domain.exceptions.version_cambiada_exception import VersionCambiadaException
from core.domain.vo.mes import Mes
from finanzas.application.modificar_movimiento_use_case.dtos.modificar_movimiento_input_dto import (
    ModificarMovimientoInputDTO,
)
from finanzas.domain.events.movimiento_modificado_event import MovimientoModificadoEvent
from finanzas.domain.exceptions.movimiento_no_encontrado_exception import MovimientoNoEncontradoException
from finanzas.tests.fakes.mundo import HOGAR, OTRO_HOGAR, actor


def test_modificar_la_fecha_avisa_de_los_dos_meses_y_audita_solo_lo_que_cambia(mundo):
    m = mundo.movimiento(importe="-10", fecha=date(2026, 10, 1))
    entrada = ModificarMovimientoInputDTO(HOGAR, actor(), m.id, {"fecha": date(2026, 9, 30), "importe": Decimal("-11")})

    mundo.modificar.ejecutar(entrada)

    [evento] = mundo.eventos.publicados
    assert isinstance(evento, MovimientoModificadoEvent) and evento.meses == {Mes(2026, 9), Mes(2026, 10)}
    [(accion, _, _, _, cambios)] = mundo.auditoria.registros
    assert accion == Accion.MODIFICAR
    assert cambios == {"fecha": ["2026-10-01", "2026-09-30"], "importe": ["-10.00", "-11.00"]}


def test_modificar_un_movimiento_de_otro_hogar_es_no_encontrado(mundo):
    ajeno = mundo.movimiento(hogar_id=OTRO_HOGAR)
    with pytest.raises(MovimientoNoEncontradoException):
        mundo.modificar.ejecutar(ModificarMovimientoInputDTO(HOGAR, actor(), ajeno.id, {"concepto": "mío"}))


def test_modificar_una_version_anterior_es_version_cambiada_y_no_pisa_nada(mundo):
    m = mundo.movimiento(concepto="Pan")  # Ana y Luis leen la versión 1
    de_ana = ModificarMovimientoInputDTO(HOGAR, actor(), m.id, {"concepto": "Pan de Ana"}, version_esperada=1)
    mundo.modificar.ejecutar(de_ana)
    de_luis = ModificarMovimientoInputDTO(HOGAR, actor(), m.id, {"notas": "de Luis"}, version_esperada=1)
    with pytest.raises(VersionCambiadaException):  # If-Match, módulo 39
        mundo.modificar.ejecutar(de_luis)
    guardado = mundo.movimientos.obtener(HOGAR, m.id)
    assert (guardado.concepto, guardado.notas, guardado.version) == ("Pan de Ana", "", 2)
    assert len(mundo.eventos.publicados) == 1  # ni evento ni auditoría del cambio rechazado


def test_modificar_pregunta_el_dia_en_la_zona_del_hogar(mundo):
    m = mundo.movimiento()
    entrada = ModificarMovimientoInputDTO(HOGAR, actor(), m.id, {"concepto": "Pan"}, zona_horaria="America/Mexico_City")
    mundo.modificar.ejecutar(entrada)
    assert mundo.reloj.zonas == ["America/Mexico_City"]
