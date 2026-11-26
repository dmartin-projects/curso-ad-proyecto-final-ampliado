# maquetador/application/atender_encargo_use_case/dtos/entregado_output_dto.py (módulo 122)
from pydantic import BaseModel, ConfigDict


class EntregadoOutputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    trabajo_id: str
    clave: str
    tamano: int
    sha256: str
