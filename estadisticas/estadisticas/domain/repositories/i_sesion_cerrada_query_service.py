# estadisticas/domain/repositories/i_sesion_cerrada_query_service.py — el lado de LECTURA (CQRS, módulo 92)
from abc import ABC, abstractmethod


class ISesionCerradaQueryService(ABC):
    @abstractmethod
    async def cerrada(self, sid: str) -> bool:
        """¿Se ha cerrado esa sesión y sus access tokens pueden seguir vivos?"""
