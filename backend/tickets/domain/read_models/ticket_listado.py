# tickets/domain/read_models/ticket_listado.py — un ticket con sus líneas y su gasto, para leerlo (módulo 88)
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from tickets.domain.read_models.gasto_del_ticket import GastoDelTicket
from tickets.domain.read_models.linea_listada import LineaListada


@dataclass(frozen=True, slots=True)
class TicketListado:
    id: int
    estado: str
    cuenta_id: int
    nombre_original: str
    tipo: str
    archivo: str
    confianza: Decimal | None
    error: str
    datos_ia: dict
    intentos: int
    lineas: tuple[LineaListada, ...]
    gasto: GastoDelTicket | None
    creado: datetime
    procesado_en: datetime | None
