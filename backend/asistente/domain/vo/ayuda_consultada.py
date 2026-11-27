# asistente/domain/vo/ayuda_consultada.py — lo que deja buscar_ayuda fuera del modelo (módulo 100)
from dataclasses import dataclass

from asistente.domain.vo.respuesta_llm import RespuestaLLM


@dataclass(frozen=True, slots=True)
class AyudaConsultada:
    fuentes: tuple[tuple[str, str], ...]  # (documento#sección, título del documento): las secciones citadas
    llamadas: tuple[RespuestaLLM, ...] = ()  # las del modelo auxiliar (reescribir y ordenar): se pagan
