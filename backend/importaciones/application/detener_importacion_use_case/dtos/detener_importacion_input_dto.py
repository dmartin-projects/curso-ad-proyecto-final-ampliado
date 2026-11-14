# importaciones/application/detener_importacion_use_case/dtos/detener_importacion_input_dto.py (módulos 79 y 88)
from dataclasses import dataclass

from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class DetenerImportacionInputDTO:
    hogar_id: int
    actor: Actor
    importacion_id: int
