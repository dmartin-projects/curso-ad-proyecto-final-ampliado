# estadisticas/application/obtener_resumen_informe_use_case/dtos/dia_de_mas_gasto_output_dto.py (módulo 119)
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DiaDeMasGastoOutputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    dia: int  # 1 = lunes … 7 = domingo (ISO): el nombre lo pone quien lo enseña, en su idioma
    gasto_medio: Decimal
