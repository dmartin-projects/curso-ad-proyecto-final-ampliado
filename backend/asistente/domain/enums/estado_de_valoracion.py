# asistente/domain/enums/estado_de_valoracion.py — en qué punto está la revisión de un 👎 (módulo 103)
from enum import StrEnum


class EstadoDeValoracion(StrEnum):
    PENDIENTE = "pendiente"  # nadie la ha mirado
    CASO = "caso"  # ya es un caso del golden set: si el fallo vuelve, la puerta del CI lo para
    DESCARTADA = "descartada"  # mirada y sin fallo del asistente (no había datos, la pregunta era ambigua…)
