# informes/application/ports/i_estadisticas_del_informe.py — lo que el informe lleva del servicio de estadísticas
# (módulo 119)
from abc import ABC, abstractmethod

from core.domain.vo.mes import Mes
from informes.domain.read_models.datos_del_informe import EstadisticasDelInforme


class IEstadisticasDelInforme(ABC):
    """Otro servicio, en las palabras de los informes. El adapter (infrastructure/estadisticas/) lo pide por HTTP con
    el token de servicio de Django; el use case no sabe que hay red, token ni JSON."""

    @abstractmethod
    def del_mes(self, hogar_id: int, mes: Mes) -> EstadisticasDelInforme:
        """La tendencia de 6 meses y el día de más gasto. EstadisticasNoDisponiblesException si ahora no se puede."""
