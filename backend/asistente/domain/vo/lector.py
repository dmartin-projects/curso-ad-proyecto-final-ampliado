# asistente/domain/vo/lector.py — quién busca en los documentos del hogar (módulo 100b)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Lector:
    """Lo exige TODA búsqueda en el índice de documentos: no hay una forma de buscar sin decir quién busca, así que
    no hay una forma de olvidarse del filtro. Sale de la sesión (ContextoPregunta), nunca de lo que diga el modelo."""

    hogar_id: int
    usuario_id: int
