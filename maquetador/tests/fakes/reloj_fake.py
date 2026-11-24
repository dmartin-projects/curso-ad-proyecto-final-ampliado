"""IReloj con un momento fijo (módulo 118)."""

from datetime import datetime

from maquetador.application.ports.i_reloj import IReloj


class RelojFake(IReloj):
    def __init__(self, ahora: datetime):
        self._ahora = ahora

    def ahora(self) -> datetime:
        return self._ahora
