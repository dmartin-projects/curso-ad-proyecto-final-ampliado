# estadisticas/application/obtener_resumen_informe_use_case/dtos/obtener_resumen_informe_input_dto.py (módulo 119)
from pydantic import BaseModel, ConfigDict


class ObtenerResumenInformeInputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    hogar_id: int
    mes: str  # "2026-10": el mes del informe
