# estadisticas/application/ports/i_unidad_de_trabajo.py — la transacción del use case (módulo 89)
#
# Qué operaciones van juntas lo decide la aplicación; cómo se hace una transacción (SQLAlchemy, una ContextVar, un
# pool) es de infraestructura (infrastructure/database/sql/unidad_de_trabajo_sql.py).
from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager


class IUnidadDeTrabajo(ABC):
    """`async with uow:` todo lo de dentro se confirma junto o no se confirma. Si ya hay una transacción abierta (una
    unidad de trabajo dentro de otra), se une a ella: la confirma la de fuera."""

    @abstractmethod
    async def __aenter__(self) -> "IUnidadDeTrabajo": ...

    @abstractmethod
    async def __aexit__(self, *excepcion) -> None: ...

    @abstractmethod
    def savepoint(self) -> AbstractAsyncContextManager:
        """Una transacción dentro de la transacción: si falla lo de dentro, se deshace solo eso."""
