# asistente/domain/services/citas.py — las citas de una respuesta sobre los documentos (módulo 100b)
"""El modelo cita así: «La garantía dura tres años [D12·p2].» Cada cita dice de qué documento y página sale el dato,
y la interfaz la convierte en un enlace. Pero un modelo también puede inventarse una cita con buena pinta: estas
funciones las separan comparando con las fuentes que de verdad le dio la tool en esta respuesta."""

import re

CITA = re.compile(r"\[(D\d+·p\d+)\]")


def citas_de(texto: str) -> list[str]:
    return list(dict.fromkeys(CITA.findall(texto)))


def citas_inventadas(texto: str, validas: set[str]) -> list[str]:
    return [c for c in citas_de(texto) if c not in validas]
