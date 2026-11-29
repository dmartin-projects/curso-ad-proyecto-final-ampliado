# estadisticas/application/obtener_resumen_informe_use_case/i_obtener_resumen_informe_use_case.py (módulo 119)
from abc import ABC, abstractmethod

from estadisticas.application.obtener_resumen_informe_use_case.dtos.obtener_resumen_informe_input_dto import (
    ObtenerResumenInformeInputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.dtos.resumen_informe_output_dto import (
    ResumenInformeOutputDTO,
)


class IObtenerResumenInformeUseCase(ABC):
    @abstractmethod
    async def ejecutar(self, entrada: ObtenerResumenInformeInputDTO) -> ResumenInformeOutputDTO: ...
