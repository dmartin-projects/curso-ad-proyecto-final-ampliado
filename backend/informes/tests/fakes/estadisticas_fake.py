# informes/tests/fakes/estadisticas_fake.py — IEstadisticasDelInforme: unas estadísticas fijas, o caído (módulo 119)
from datetime import date
from decimal import Decimal

from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.domain.read_models.datos_del_informe import (
    DiaDeMasGastoDelInforme,
    EstadisticasDelInforme,
    MesDeTendenciaDelInforme,
)


def estadisticas_de_octubre() -> EstadisticasDelInforme:
    """Las mismas que el test del PDF del maquetador (maquetador/tests/fakes/datos.py)."""
    tendencia = tuple(
        MesDeTendenciaDelInforme(date(2026, n, 1), Decimal(g), Decimal("2000"), Decimal("2000") - Decimal(g))
        for n, g in ((5, "900"), (6, "1100.5"), (7, "0"), (8, "1500"), (9, "980"), (10, "1254.50"))
    )
    return EstadisticasDelInforme(tendencia=tendencia, dia_de_mas_gasto=DiaDeMasGastoDelInforme(5, Decimal("72.30")))


class EstadisticasFake(IEstadisticasDelInforme):
    def __init__(self, caido: bool = False):
        self.caido, self.pedidas = caido, []

    def del_mes(self, hogar_id, mes):
        self.pedidas.append((hogar_id, mes))
        if self.caido:
            raise EstadisticasNoDisponiblesException("de prueba")
        return estadisticas_de_octubre()
