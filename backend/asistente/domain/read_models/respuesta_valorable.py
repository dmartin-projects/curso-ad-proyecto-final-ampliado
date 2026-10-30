# asistente/domain/read_models/respuesta_valorable.py — una respuesta que se puede valorar (módulo 103)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RespuestaValorable:
    mensaje_id: int
    prompt: str  # la versión del system prompt que la escribió ("" si no consta)
