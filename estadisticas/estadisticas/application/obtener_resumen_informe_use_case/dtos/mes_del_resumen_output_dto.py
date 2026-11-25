# estadisticas/application/obtener_resumen_informe_use_case/dtos/mes_del_resumen_output_dto.py (módulo 119)
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class MesDelResumenOutputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    mes: str  # "2026-10"
    gastos: Decimal
    ingresos: Decimal
    ahorro: Decimal
