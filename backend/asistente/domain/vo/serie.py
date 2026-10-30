# asistente/domain/vo/serie.py — una serie de un gráfico: un nombre y un valor por etiqueta (módulo 97)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Serie:
    nombre: str
    valores: tuple[float, ...]
