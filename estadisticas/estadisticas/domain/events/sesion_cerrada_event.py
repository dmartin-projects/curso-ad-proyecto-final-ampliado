# estadisticas/domain/events/sesion_cerrada_event.py — una sesión de Gastos que se ha cerrado (módulo 92)
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class SesionCerradaEvent:
    """Desde ya, sus access tokens no valen aquí. `hasta`: cuándo caduca el último que pudo emitirse; después ya no
    hace falta recordarla (el token caducado no pasa la validación del JWT)."""

    sid: str
    hasta: datetime
