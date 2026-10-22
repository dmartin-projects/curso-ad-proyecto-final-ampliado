# core/infrastructure/tasks/purgar_claves_idempotencia_task.py — mantenimiento de las Idempotency-Key (módulos 39 y 88)
from celery import shared_task

from core.infrastructure.api.idempotencia import purgar_caducadas


# name= explícito: el nombre de siempre, el que usa CELERY_BEAT_SCHEDULE (core.tasks.…)
@shared_task(name="core.tasks.purgar_claves_idempotencia", ignore_result=True)
def purgar_claves_idempotencia() -> int:
    """Cada noche, las Idempotency-Key de hace más de 24 h: ya no hay reintentos que las usen."""
    return purgar_caducadas()
