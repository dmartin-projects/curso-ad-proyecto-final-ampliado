"""ObtenerResumenInformeUseCase con fakes (módulo 119): qué periodos pide y el día de más gasto. Sin base de datos."""

from datetime import date
from decimal import Decimal

import pytest

from estadisticas.application.obtener_resumen_informe_use_case.dtos.obtener_resumen_informe_input_dto import (
    ObtenerResumenInformeInputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.obtener_resumen_informe_use_case import (
    ObtenerResumenInformeUseCase,
)
from estadisticas.domain.exceptions.mes_mal_formado_exception import MesMalFormadoException
from tests.fakes.memoria import Memoria
from tests.fakes.movimiento_query_service_fake import MovimientoQueryServiceFake
from tests.fakes.progreso_query_service_fake import ProgresoQueryServiceFake
from tests.fakes.reloj_fake import RelojFake
from tests.fakes.unidad_de_trabajo_fake import UnidadDeTrabajoFake

pytestmark = pytest.mark.anyio  # los use cases son async: anyio ejecuta cada test en un event loop


def caso(hoy=date(2026, 11, 1), por_dia=None):
    movimientos = MovimientoQueryServiceFake(por_dia)
    uc = ObtenerResumenInformeUseCase(
        uow=UnidadDeTrabajoFake(Memoria()),
        movimientos=movimientos,
        progreso=ProgresoQueryServiceFake(),
        reloj=RelojFake(hoy),
    )
    return uc, movimientos


async def test_el_informe_de_octubre_el_dia_1_de_noviembre():
    uc, movimientos = caso(por_dia={5: Decimal("90"), 1: Decimal("20")})  # octubre de 2026: 5 viernes, 4 lunes

    r = await uc.ejecutar(ObtenerResumenInformeInputDTO(hogar_id=7, mes="2026-10"))

    tendencia, del_mes = movimientos.consultas
    assert (tendencia.hogar_id, tendencia.periodo.desde, tendencia.periodo.antes_de) == (
        7,
        date(2026, 5, 1),
        date(2026, 11, 1),
    )  # los 6 meses que terminan en octubre
    assert (del_mes.periodo.desde, del_mes.periodo.antes_de) == (date(2026, 10, 1), date(2026, 11, 1))
    assert (r.mes, r.dia_de_mas_gasto.dia, r.dia_de_mas_gasto.gasto_medio) == ("2026-10", 5, Decimal("18.00"))


async def test_un_mes_sin_gastos_no_tiene_dia_de_mas_gasto():
    uc, _ = caso()
    assert (await uc.ejecutar(ObtenerResumenInformeInputDTO(hogar_id=7, mes="2026-10"))).dia_de_mas_gasto is None


async def test_un_mes_mal_formado():
    uc, _ = caso()
    with pytest.raises(MesMalFormadoException):
        await uc.ejecutar(ObtenerResumenInformeInputDTO(hogar_id=7, mes="2026-1"))
