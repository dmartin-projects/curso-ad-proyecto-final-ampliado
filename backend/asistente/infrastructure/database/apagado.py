# asistente/infrastructure/database/apagado.py — el apagado de emergencia en vigor (ejercicio 1 del 107)
from django.db.models import Q
from django.utils import timezone

from asistente.infrastructure.database.models.apagado_model import Apagado


def apagado_en_vigor() -> Apagado | None:
    """El de manage.py interruptor_asistente, si está en vigor (sin `hasta`, o con un `hasta` que no ha llegado). Una
    consulta por la clave primaria: se mira en cada pregunta."""
    return Apagado.objects.filter(Q(hasta__isnull=True) | Q(hasta__gt=timezone.now()), pk=1).first()
