# maquetador/infrastructure/clock/reloj_sistema.py (módulo 118)
from datetime import datetime
from zoneinfo import ZoneInfo

from maquetador.application.ports.i_reloj import IReloj


class RelojSistema(IReloj):
    """La hora del sistema en la zona del servicio. El contenedor va en UTC: sin zona, el pie diría las 06:00 de un
    informe generado a las 07:00 de Madrid."""

    def __init__(self, zona: str):
        self.zona = ZoneInfo(zona)

    def ahora(self) -> datetime:
        return datetime.now(self.zona)
