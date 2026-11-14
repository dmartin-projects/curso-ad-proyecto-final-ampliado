# core/application/ports/i_reloj.py (módulos 87 y 88)
from abc import ABC, abstractmethod
from datetime import date, datetime


class IReloj(ABC):
    """Qué día es hoy (en la zona que se pida) y qué hora es (aware, en UTC). En Django, los de verdad; en los tests, fijos."""

    @abstractmethod
    def hoy(self, zona: str | None = None) -> date:
        """El día de hoy en `zona` (la del hogar: "Pacific/Auckland"); sin zona, en la del proyecto.

        "Hoy" depende de dónde: a las 23:30 en Madrid ya es mañana en Auckland. Las reglas de un hogar (no apuntar
        gastos futuros) usan la zona del hogar, como el dashboard; sin ella, un hogar lejano no podría apuntar el
        gasto de "hoy" durante unas horas.
        """

    @abstractmethod
    def ahora(self) -> datetime:
        """Con zona horaria (aware): caducidades, fechas de proceso, marcas de publicación (módulo 88)."""
