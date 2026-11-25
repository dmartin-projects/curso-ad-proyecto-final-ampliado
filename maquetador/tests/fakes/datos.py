"""Unos datos del informe de ejemplo, los mismos del test del PDF de Django (módulos 78 y 88)."""

from datetime import date
from decimal import Decimal

from maquetador.domain.vo.datos_del_informe import (
    CategoriaDelInforme,
    DatosDelInforme,
    DiaDeMasGasto,
    EstadisticasDelInforme,
    MesDeTendencia,
    MovimientoDelInforme,
    PresupuestoDelInforme,
    ResumenDelInforme,
)

OCT = date(2026, 10, 1)


def datos_de_octubre(hogar: str = "Casa") -> DatosDelInforme:
    resumen = ResumenDelInforme(
        mes=OCT,
        gastos=Decimal("1254.50"),
        ingresos=Decimal("2000"),
        balance=Decimal("745.50"),
        variacion=Decimal("12.25"),
        por_categoria=(
            CategoriaDelInforme("Comida", "#1e88e5", Decimal("1234.50"), Decimal("98.4")),
            CategoriaDelInforme("Sin categoría", "#9e9e9e", Decimal("20.00"), Decimal("1.6")),
        ),
        presupuestos=(PresupuestoDelInforme("Comida", Decimal("1000"), Decimal("1234.50"), 123),),
    )
    movimientos = (
        MovimientoDelInforme(date(2026, 10, 2), "Muebles", "Común", Decimal("-1234.50"), "Comida"),
        MovimientoDelInforme(date(2026, 10, 5), "Cine", "Común", Decimal("-20"), None),
    )
    return DatosDelInforme(hogar=hogar, resumen=resumen, movimientos=movimientos)


def estadisticas_de_octubre() -> EstadisticasDelInforme:
    """Módulo 119: la sección del servicio de estadísticas (los mismos que el test del PDF de Django)."""
    tendencia = tuple(
        MesDeTendencia(date(2026, n, 1), Decimal(gastos), Decimal("2000"), Decimal("2000") - Decimal(gastos))
        for n, gastos in ((5, "900"), (6, "1100.5"), (7, "0"), (8, "1500"), (9, "980"), (10, "1254.50"))
    )
    return EstadisticasDelInforme(tendencia=tendencia, dia_de_mas_gasto=DiaDeMasGasto(5, Decimal("72.30")))
