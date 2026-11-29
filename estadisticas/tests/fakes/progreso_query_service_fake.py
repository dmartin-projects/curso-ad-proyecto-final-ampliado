"""IProgresoQueryService sin base de datos (módulo 89)."""

from estadisticas.domain.repositories.i_progreso_query_service import IProgresoQueryService


class ProgresoQueryServiceFake(IProgresoQueryService):
    def __init__(self, ultimo=None):
        self._ultimo = ultimo

    async def ultimo_evento(self):
        return self._ultimo
