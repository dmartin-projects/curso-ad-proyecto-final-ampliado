# maquetador/application/maquetar_informe_use_case/dtos/maquetar_informe_input_dto.py (módulo 118)
from pydantic import BaseModel, ConfigDict

from maquetador.domain.vo.datos_del_informe import DatosDelInforme


class MaquetarInformeInputDTO(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)  # DatosDelInforme: un value object del dominio

    datos: DatosDelInforme
    idioma: str = ""  # "es", "en"; vacío: español
