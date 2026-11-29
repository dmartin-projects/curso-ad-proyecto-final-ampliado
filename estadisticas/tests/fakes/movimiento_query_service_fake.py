"""IMovimientoQueryService sin base de datos: devuelve lo que el test le da y apunta qué le preguntaron (módulo 89).

Las sumas de verdad las hace PostgreSQL (se prueban por la API); aquí lo que interesa es la regla del use case:
qué periodo pide (el mes en curso, solo hasta hoy; un `hasta` futuro, como el actual).
"""

from decimal import Decimal

from estadisticas.domain.repositories.i_movimiento_query_service import IMovimientoQueryService


class MovimientoQueryServiceFake(IMovimientoQueryService):
    def __init__(self, por_dia: dict[int, Decimal] | None = None):
        self.por_dia = por_dia or {}
        self.consultas = []  # las PeriodoDelHogarQuery que ha recibido

    async def tendencia(self, query):
        self.consultas.append(query)
        return []

    async def gasto_por_dia_de_la_semana(self, query):
        self.consultas.append(query)
        return self.por_dia

    async def sin_revisar(self, query):
        self.consultas.append(query)
        return []
