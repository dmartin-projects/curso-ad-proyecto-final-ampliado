# tickets/domain/read_models/gasto_del_ticket.py — el gasto que creó un ticket, para leerlo (módulo 88)
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class GastoDelTicket:
    """El movimiento que creó el ticket, con lo que enseña la pantalla del ticket."""

    id: int
    fecha: date
    importe: Decimal
    concepto: str
    categoria_id: int | None
    revisado: bool
