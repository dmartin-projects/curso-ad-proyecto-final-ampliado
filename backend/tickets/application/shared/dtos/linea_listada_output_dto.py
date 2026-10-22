# tickets/application/shared/dtos/linea_listada_output_dto.py — una línea de un ticket leído (módulo 88)
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class LineaListadaOutputDTO:
    orden: int
    descripcion: str
    cantidad: Decimal
    precio_unitario: Decimal
    importe: Decimal
