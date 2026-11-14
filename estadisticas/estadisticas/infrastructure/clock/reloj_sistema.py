# estadisticas/infrastructure/clock/reloj_sistema.py — IReloj con el reloj del sistema (módulo 89)
from datetime import date, datetime
from zoneinfo import ZoneInfo

from estadisticas.application.ports.i_reloj import IReloj


class RelojSistema(IReloj):
    def __init__(self, zona: str, ahora=datetime.now):  # `ahora`: para el test, que no puede esperar a medianoche
        self.zona, self._ahora = ZoneInfo(zona), ahora

    def hoy(self) -> date:
        return self._ahora(self.zona).date()  # no date.today(): esa es la del contenedor (UTC)
