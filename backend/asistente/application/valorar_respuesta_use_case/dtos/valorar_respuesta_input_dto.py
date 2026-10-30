# asistente/application/valorar_respuesta_use_case/dtos/valorar_respuesta_input_dto.py (módulo 103)
from dataclasses import dataclass

from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class ValorarRespuestaInputDTO:
    hogar_id: int
    actor: Actor
    conversacion_id: int
    mensaje_id: int
    valor: ValorDeValoracion
    comentario: str = ""
