# informes/infrastructure/tasks/generar_informes_mensuales_task.py — la coordinadora de Celery Beat (módulos 26, 78 y 88)
import logging

from celery import shared_task
from django.utils import timezone

from informes.application.listar_hogares_sin_informe_use_case.dtos.listar_hogares_sin_informe_input_dto import (
    ListarHogaresSinInformeInputDTO,
)
from informes.infrastructure import container
from informes.infrastructure.tasks.generar_informe_task import generar_informe

logger = logging.getLogger(__name__)


# name= explícito: el nombre de siempre, el que usa CELERY_BEAT_SCHEDULE (y la tabla de django-celery-beat)
@shared_task(name="informes.tasks.generar_informes_mensuales", ignore_result=True)
def generar_informes_mensuales() -> int:
    """Coordinadora, CADA HORA (Celery Beat): en cada zona horaria donde ya son las 7:00 del día 1, encola UNA tarea
    por hogar (módulo 26), no un bucle de horas. El resto del día 1 recoge lo que una hora caída se dejara."""
    pendientes = container.listar_hogares_sin_informe().ejecutar(ListarHogaresSinInformeInputDTO(timezone.now()))
    for hogar_id, mes in pendientes:
        generar_informe.delay(hogar_id, mes.inicio.isoformat())
    logger.info("Informes encolados: %s", len(pendientes))
    return len(pendientes)
