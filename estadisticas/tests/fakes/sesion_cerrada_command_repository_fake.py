"""ISesionCerradaCommandRepository en memoria (módulo 92)."""

from datetime import datetime

from estadisticas.domain.repositories.i_sesion_cerrada_command_repository import ISesionCerradaCommandRepository
from tests.fakes.memoria import Memoria


class SesionCerradaCommandRepositoryFake(ISesionCerradaCommandRepository):
    def __init__(self, memoria: Memoria):
        self.memoria = memoria

    async def guardar(self, sid: str, hasta: datetime) -> bool:
        actual = self.memoria.sesiones_cerradas.get(sid)
        self.memoria.sesiones_cerradas[sid] = max(actual, hasta) if actual else hasta
        return True
