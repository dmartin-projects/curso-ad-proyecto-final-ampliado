# informes/application/ports/i_estadisticas_del_informe.py — lo que el informe lleva del servicio de estadísticas
# (módulos 119 y 123)
from abc import ABC, abstractmethod

from core.domain.vo.mes import Mes
from informes.domain.read_models.datos_del_informe import EstadisticasDelInforme


class IEstadisticasDelInforme(ABC):
    """Otro servicio, en las palabras de los informes. El adapter (infrastructure/estadisticas/) lo pide por HTTP con
    el token de Django en su nombre (el informe del día 1) o en el de la persona que espera (la vista previa, módulo
    123); el use case no sabe que hay red, token ni JSON, ni en nombre de quién se llama."""

    @abstractmethod
    def del_mes(self, hogar_id: int, mes: Mes) -> EstadisticasDelInforme:
        """La tendencia de 6 meses y el día de más gasto. EstadisticasNoDisponiblesException si ahora no se puede."""
