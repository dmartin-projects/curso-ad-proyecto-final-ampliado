# asistente/domain/read_models/cifra.py — una cifra de la respuesta, para comprobarla contra el texto (módulo 96)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Cifra:
    concepto: str  # "Gasto de septiembre"
    importe: str  # tal como aparece en el texto: "776,59 €"
