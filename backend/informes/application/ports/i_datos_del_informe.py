# informes/application/ports/i_datos_del_informe.py — lo que el informe necesita de finanzas y hogares (módulo 88)
from abc import ABC, abstractmethod

from core.domain.vo.mes import Mes
from informes.domain.read_models.datos_del_informe import DatosDelInforme


class IDatosDelInforme(ABC):
    """Un query port: lo que el informe necesita leer de otras apps, en SUS palabras. El adapter
    (infrastructure/finanzas/) lo traduce a los query services de finanzas y al modelo de hogares."""

    @abstractmethod
    def del_mes(self, hogar_id: int, mes: Mes) -> DatosDelInforme:
        """El nombre del hogar, el resumen del mes (como el dashboard) y sus movimientos ordenados por la categoría."""
