# asistente/domain/enums/valor_de_valoracion.py — lo que dice la persona de una respuesta: 👍 o 👎 (módulo 103)
from enum import StrEnum


class ValorDeValoracion(StrEnum):
    BIEN = "bien"  # 👍
    MAL = "mal"  # 👎: entra en la cola de revisión
