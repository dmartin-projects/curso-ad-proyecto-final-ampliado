# core/infrastructure/clock/reloj_django.py — IReloj con Django (módulos 87 y 88)
from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.utils import timezone

from core.application.ports.i_reloj import IReloj


class RelojDjango(IReloj):
    def hoy(self, zona: str | None = None) -> date:
        # Sin zona, la del proyecto (TIME_ZONE). La del hogar ya está validada (comprobar_zona_horaria)
        return timezone.localdate(timezone=ZoneInfo(zona)) if zona else timezone.localdate()

    def ahora(self) -> datetime:
        return timezone.now()  # aware, en UTC: como auto_now y los DateTimeField
