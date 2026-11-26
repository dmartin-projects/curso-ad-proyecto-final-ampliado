# informes/infrastructure/tasks/barrer_encargos_task.py — el timeout de los encargos al maquetador (módulo 122)
import logging

from celery import shared_task

from informes.application.barrer_encargos_use_case.dtos.barrer_encargos_input_dto import BarrerEncargosInputDTO
from informes.infrastructure import container

logger = logging.getLogger(__name__)


# Cada 5 minutos (CELERY_BEAT_SCHEDULE). Sin encargos en curso (con el maquetador local o por gRPC), una consulta que
# no encuentra nada en un índice parcial vacío
@shared_task(name="informes.tasks.barrer_encargos", ignore_result=True)
def barrer_encargos() -> int:
    barrido = container.barrer_encargos().ejecutar(BarrerEncargosInputDTO())
    if barrido.reenviados or barrido.fallidos:
        logger.warning(
            "Encargos sin respuesta: %s reenviados, %s fallidos", len(barrido.reenviados), len(barrido.fallidos)
        )
    return len(barrido.reenviados) + len(barrido.fallidos)
