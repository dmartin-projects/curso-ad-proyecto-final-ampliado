# maquetador/application/atender_encargo_use_case/dtos/atender_encargo_input_dto.py (módulo 122)
from pydantic import BaseModel, ConfigDict

from maquetador.application.maquetar_informe_use_case.dtos.maquetar_informe_input_dto import MaquetarInformeInputDTO


class AtenderEncargoInputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    trabajo_id: str
    maquetar: MaquetarInformeInputDTO  # los mismos datos que por gRPC
    url: str  # dónde subirlo
    clave: str  # lo que se contesta: la clave de ese objeto
