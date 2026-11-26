# informes/application/shared/con_estadisticas.py — los datos del informe con su sección de estadísticas (módulos 119, 122
# y 123)
import logging
from dataclasses import replace

from core.domain.vo.mes import Mes
from informes.application.ports.i_datos_del_informe import IDatosDelInforme
from informes.application.ports.i_estadisticas_del_informe import IEstadisticasDelInforme
from informes.domain.exceptions.estadisticas_no_disponibles_exception import EstadisticasNoDisponiblesException
from informes.domain.read_models.datos_del_informe import DatosDelInforme

logger = logging.getLogger(__name__)


def datos_del_mes(
    datos: IDatosDelInforme, estadisticas: IEstadisticasDelInforme | None, hogar_id: int, mes: Mes
) -> DatosDelInforme:
    """Lo que lleva el PDF (de finanzas y hogares) y, si hay servicio de estadísticas, su sección. Degradación: si
    estadísticas no contesta, el informe sale igual, sin la sección y con una nota. Una sección secundaria no tumba lo
    principal (el PDF del mes). Lo usan el informe síncrono y el encargo por la cola (el mismo informe) y, desde el
    123, la vista previa: con su adapter en nombre de la persona, la misma degradación."""
    del_mes = datos.del_mes(hogar_id, mes)
    if estadisticas is None:
        return del_mes
    try:
        return replace(del_mes, estadisticas=estadisticas.del_mes(hogar_id, mes))
    except EstadisticasNoDisponiblesException as e:
        logger.warning("Informe del hogar %s (%s) sin estadísticas: %s", hogar_id, mes, e.motivo)
        return replace(del_mes, estadisticas_no_disponibles=True)
