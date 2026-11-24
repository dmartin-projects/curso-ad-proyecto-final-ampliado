"""El domain service de las medias por día de la semana (módulo 89). Sin base de datos."""

from decimal import Decimal

from estadisticas.domain.services.medias_por_dia import gasto_medio_por_dia
from estadisticas.domain.vo.mes import Mes
from estadisticas.domain.vo.periodo import Periodo


def test_gasto_medio_por_dia():
    medias = gasto_medio_por_dia({2: Decimal("100"), 1: Decimal("40")}, Periodo.de_meses(Mes(2026, 9), 1))
    assert medias[:3] == [(1, "lunes", Decimal("10.00")), (2, "martes", Decimal("20.00")), (3, "miércoles", 0)]


def test_un_periodo_de_menos_de_siete_dias_no_divide_entre_cero():
    # ?meses=1 el día 4 del mes: del 1 al 3, tres días de la semana tienen alguno; los demás, sin el `if`, 0/0: un 500
    from datetime import date

    periodo = Periodo.de_meses_hasta_hoy(Mes(2026, 11), 1, date(2026, 11, 4))
    medias = dict((d, m) for d, _, m in gasto_medio_por_dia({7: Decimal("30")}, periodo))
    assert medias[7] == Decimal("30.00") and medias[4] == Decimal("0.00")
