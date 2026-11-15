# tickets/domain/read_models/ticket_para_leer.py — lo que la Lambda necesita para leer un ticket (módulo 86b)
from dataclasses import dataclass


@dataclass(frozen=True)
class TicketParaLeer:
    """Lo justo para leer un ticket fuera de la app, sin base de datos: dónde está el archivo (una URL firmada que
    caduca en minutos), de qué tipo es, el texto de un intento anterior si sirvió y las categorías del hogar."""

    ticket_id: int
    tipo_archivo: str
    url_archivo: str
    texto: str  # "" si hay que pasar el OCR
    categorias: tuple[str, ...]
