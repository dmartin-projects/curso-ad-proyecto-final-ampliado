# importaciones/infrastructure/tasks/rescatar_importaciones_atascadas_task.py — adapter de entrada de Celery Beat (módulos 75 y 88)
from celery import shared_task

from importaciones.application.rescatar_importaciones_atascadas_use_case.dtos.rescatar_importaciones_atascadas_input_dto import (  # noqa: E501
    RescatarImportacionesAtascadasInputDTO,
)
from importaciones.infrastructure import container

RESCATAR = "importaciones.tasks.rescatar_importaciones_atascadas"


@shared_task(name=RESCATAR, ignore_result=True)
def rescatar_importaciones_atascadas() -> int:
    return container.rescatar_importaciones_atascadas().ejecutar(RescatarImportacionesAtascadasInputDTO())
