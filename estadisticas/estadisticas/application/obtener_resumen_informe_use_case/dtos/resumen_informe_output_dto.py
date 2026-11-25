# estadisticas/application/obtener_resumen_informe_use_case/dtos/resumen_informe_output_dto.py (módulo 119)
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from estadisticas.application.obtener_resumen_informe_use_case.dtos.dia_de_mas_gasto_output_dto import (
    DiaDeMasGastoOutputDTO,
)
from estadisticas.application.obtener_resumen_informe_use_case.dtos.mes_del_resumen_output_dto import (
    MesDelResumenOutputDTO,
)


class ResumenInformeOutputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    hogar_id: int
    mes: str
    ultimo_evento: datetime | None  # hasta dónde llega la proyección (consistencia eventual)
    tendencia: list[MesDelResumenOutputDTO]  # los 6 meses que terminan en `mes`, también los que no tienen nada
    dia_de_mas_gasto: DiaDeMasGastoOutputDTO | None  # None: el mes no tuvo gastos
