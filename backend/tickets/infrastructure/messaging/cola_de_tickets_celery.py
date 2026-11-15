# tickets/infrastructure/messaging/cola_de_tickets_celery.py — IColaDeTickets con Celery (módulos 74 y 86b)
from celery import current_app

from tickets.application.ports.i_cola_de_tickets import IColaDeTickets

PROCESAR_TICKET = "tickets.tasks.procesar_ticket"


class ColaDeTicketsCelery(IColaDeTickets):
    """La tarea de siempre, en la cola "ocr" de RabbitMQ: la lee el worker con Tesseract de la misma máquina."""

    def encolar(self, ticket_id: int) -> None:
        # La tarea, por su nombre (el de name=, módulo 87): messaging no importa tasks/, que está por encima
        current_app.tasks[PROCESAR_TICKET].delay(ticket_id)
