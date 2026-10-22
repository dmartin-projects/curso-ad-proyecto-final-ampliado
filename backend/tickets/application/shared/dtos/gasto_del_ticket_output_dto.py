# tickets/application/shared/dtos/gasto_del_ticket_output_dto.py — el gasto de un ticket leído (módulo 88)
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class GastoDelTicketOutputDTO:
    id: int
    fecha: date
    importe: Decimal
    concepto: str
    categoria_id: int | None
    revisado: bool
