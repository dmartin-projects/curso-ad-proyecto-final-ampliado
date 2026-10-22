# tickets/domain/read_models/linea_listada.py — una línea de un ticket, para leerla (módulo 88)
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class LineaListada:
    orden: int
    descripcion: str
    cantidad: Decimal
    precio_unitario: Decimal
    importe: Decimal
