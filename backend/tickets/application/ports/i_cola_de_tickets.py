# tickets/application/ports/i_cola_de_tickets.py — quién procesa los tickets subidos (módulo 86b)
from abc import ABC, abstractmethod


class IColaDeTickets(ABC):
    """Encolar un ticket para que alguien lo lea. Dos adapters, elegidos por configuración (TICKETS_COLA): la tarea de
    Celery de siempre (el worker con Tesseract, en la misma máquina) o una cola SQS que lee una Lambda. Solo el id:
    en la cola no viaja nada del ticket."""

    @abstractmethod
    def encolar(self, ticket_id: int) -> None: ...
