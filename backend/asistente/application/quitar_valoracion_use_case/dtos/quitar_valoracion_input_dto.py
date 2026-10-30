# asistente/application/quitar_valoracion_use_case/dtos/quitar_valoracion_input_dto.py (módulo 103)
from dataclasses import dataclass

from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class QuitarValoracionInputDTO:
    hogar_id: int
    actor: Actor
    conversacion_id: int
    mensaje_id: int
