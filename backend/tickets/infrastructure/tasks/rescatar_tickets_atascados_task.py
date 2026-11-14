# tickets/infrastructure/tasks/rescatar_tickets_atascados_task.py — adapter de entrada de Celery Beat (módulos 74 y 88)
from celery import shared_task

from tickets.application.rescatar_tickets_atascados_use_case.dtos.rescatar_tickets_atascados_input_dto import (
    RescatarTicketsAtascadosInputDTO,
)
from tickets.infrastructure import container

RESCATAR = "tickets.tasks.rescatar_tickets_atascados"  # tickets.tasks.*: la cola ocr (es una consulta y unos encolados)


@shared_task(name=RESCATAR, ignore_result=True)
def rescatar_tickets_atascados() -> int:
    return container.rescatar_tickets_atascados().ejecutar(RescatarTicketsAtascadosInputDTO())
