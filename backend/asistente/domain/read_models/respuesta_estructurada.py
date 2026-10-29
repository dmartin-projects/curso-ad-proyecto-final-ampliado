# asistente/domain/read_models/respuesta_estructurada.py — la respuesta, en piezas para la interfaz (módulo 96)
from dataclasses import dataclass

from asistente.domain.read_models.cifra import Cifra


@dataclass(frozen=True, slots=True)
class RespuestaEstructurada:
    """El mismo contenido que el texto, con lo que una interfaz quiere pintar aparte: las cifras (para resaltarlas o
    fijarlas en el dashboard) y las preguntas de seguimiento (botones). Módulo 97: el chat."""

    texto: str
    cifras: tuple[Cifra, ...]
    seguimiento: tuple[str, ...]
