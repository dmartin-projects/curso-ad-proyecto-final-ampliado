# estadisticas/domain/repositories/i_sesion_cerrada_command_repository.py — el lado de ESCRITURA (módulo 92)
from abc import ABC, abstractmethod
from datetime import datetime


class ISesionCerradaCommandRepository(ABC):
    @abstractmethod
    async def guardar(self, sid: str, hasta: datetime) -> bool:
        """Recuerda la sesión cerrada hasta `hasta`; de paso, olvida las que ya no hace falta recordar."""
