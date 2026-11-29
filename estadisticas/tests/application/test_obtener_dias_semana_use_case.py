"""ObtenerDiasSemanaUseCase con fakes: el periodo que pide y la media (módulo 89). Sin base de datos."""

from datetime import date
from decimal import Decimal

import pytest

from estadisticas.application.obtener_dias_semana_use_case.dtos.obtener_dias_semana_input_dto import (
    ObtenerDiasSemanaInputDTO,
)
from estadisticas.application.obtener_dias_semana_use_case.obtener_dias_semana_use_case import (
    ObtenerDiasSemanaUseCase,
)
from estadisticas.domain.exceptions.mes_mal_formado_exception import MesMalFormadoException
from tests.fakes.memoria import Memoria
from tests.fakes.movimiento_query_service_fake import MovimientoQueryServiceFake
from tests.fakes.progreso_query_service_fake import ProgresoQueryServiceFake
from tests.fakes.reloj_fake import RelojFake
from tests.fakes.unidad_de_trabajo_fake import UnidadDeTrabajoFake

pytestmark = pytest.mark.anyio  # los use cases son async: anyio ejecuta cada test en un event loop


def caso(hoy: date, por_dia=None):
    movimientos = MovimientoQueryServiceFake(por_dia)
    return ObtenerDiasSemanaUseCase(
        uow=UnidadDeTrabajoFake(Memoria()),
        movimientos=movimientos,
        progreso=ProgresoQueryServiceFake(),
        reloj=RelojFake(hoy),
    ), movimientos


async def test_el_dia_3_el_mes_en_curso_cuenta_hasta_hoy():
    uc, movimientos = caso(
        date(2026, 10, 3), {6: Decimal("30")}
    )  # 30 € gastados el sábado 3 (el query service suma en positivo)
    r = await uc.ejecutar(ObtenerDiasSemanaInputDTO(hogar_id=1, meses=1))
    [consulta] = movimientos.consultas
    assert (consulta.hogar_id, consulta.periodo.desde, consulta.periodo.antes_de) == (
        1,
        date(2026, 10, 1),
        date(2026, 10, 4),
    )
    assert (r.desde, r.hasta) == (date(2026, 10, 1), date(2026, 10, 3))
    assert r.dias[5].gasto_medio == Decimal("30.00")  # un sábado en el periodo, no los cinco del mes


async def test_un_hasta_futuro_cuenta_como_el_mes_actual():
    uc, movimientos = caso(date(2026, 10, 15))
    r = await uc.ejecutar(ObtenerDiasSemanaInputDTO(hogar_id=1, meses=2, hasta="2027-03"))
    assert (r.desde, r.hasta) == (date(2026, 9, 1), date(2026, 10, 15))


async def test_un_hasta_mal_escrito_es_mes_mal_formado():
    uc, _ = caso(date(2026, 10, 15))
    with pytest.raises(MesMalFormadoException):
        await uc.ejecutar(ObtenerDiasSemanaInputDTO(hogar_id=1, meses=1, hasta="2026-1"))
