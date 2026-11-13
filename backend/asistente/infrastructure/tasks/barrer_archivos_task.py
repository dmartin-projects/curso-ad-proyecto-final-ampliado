# asistente/infrastructure/tasks/barrer_archivos_task.py — adapter de entrada de Celery Beat (módulo 107)
from celery import shared_task

from asistente.infrastructure import container

BARRER = "asistente.tasks.barrer_archivos"


@shared_task(name=BARRER, ignore_result=True)
def barrer_archivos() -> None:
    container.barrer_archivos().ejecutar()
