# maquetador/application/maquetar_informe_use_case/dtos/maquetar_informe_input_dto.py (módulos 118 y 122)
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from maquetador.domain.vo.datos_del_informe import DatosDelInforme


class MaquetarInformeInputDTO(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)  # DatosDelInforme: un value object del dominio

    datos: DatosDelInforme
    idioma: str = ""  # "es", "en"; vacío: español
    zona_horaria: str = ""  # ejercicio 2: la del «Generado el …» (IANA); vacía, la del servicio
    # Módulo 122: el momento del «Generado el …», si lo fija quien encarga (el del encargo: una entrega repetida del
    # mismo encargo dice lo mismo). Sin él, el reloj del servicio (gRPC: es ahora)
    momento: datetime | None = None
