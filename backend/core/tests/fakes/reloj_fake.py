# core/tests/fakes/reloj_fake.py — IReloj con una fecha y una hora fijas (módulos 87 y 88)
from datetime import UTC, date, datetime, time

from core.application.ports.i_reloj import IReloj


class RelojFake(IReloj):
    def __init__(self, hoy: date, ahora: datetime | None = None):
        self._hoy = hoy
        self._ahora = ahora or datetime.combine(hoy, time(12, 0), tzinfo=UTC)
        self.zonas: list[str | None] = []  # con qué zona se ha preguntado: el test comprueba que llega la del hogar

    def hoy(self, zona: str | None = None) -> date:
        self.zonas.append(zona)
        return self._hoy

    def ahora(self) -> datetime:
        return self._ahora
