"""IDatosDelInforme con los query services de finanzas y el modelo de hogares (módulo 88)."""

from datetime import date
from decimal import Decimal

import pytest

from core.domain.vo.mes import Mes
from informes.infrastructure.finanzas.datos_del_informe_en_finanzas import DatosDelInformeEnFinanzas

pytestmark = pytest.mark.django_db


def test_los_datos_del_mes_son_los_del_dashboard_y_sus_movimientos(hogar_con_datos):
    hogar, _ = hogar_con_datos

    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes(2026, 10))

    assert datos.hogar == "Piso Ruzafa"
    r = datos.resumen
    assert (r.mes, r.gastos, r.ingresos, r.balance) == (date(2026, 10, 1), Decimal("1254.50"), 2000, Decimal("745.50"))
    assert [(c.nombre, c.total) for c in r.por_categoria] == [("Comida", Decimal("1234.50")), ("Sin categoría", 20)]
    # ordenados por la categoría (los de «Sin categoría», al final), para el {% regroup %} de la plantilla
    assert [(m.categoria, m.concepto, m.cuenta) for m in datos.movimientos] == [
        ("Comida", "Muebles", "Común"),
        (None, "Nómina", "Común"),
        (None, "Cine", "Común"),
    ]
