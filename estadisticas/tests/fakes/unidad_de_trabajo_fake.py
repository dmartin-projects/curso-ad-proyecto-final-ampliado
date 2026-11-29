"""IUnidadDeTrabajo en memoria (módulo 89): la transacción y el savepoint DESHACEN de verdad, y una unidad de trabajo
dentro de otra se une a la de fuera, como la de SQLAlchemy."""

from contextlib import asynccontextmanager

from estadisticas.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from tests.fakes.memoria import Memoria


class UnidadDeTrabajoFake(IUnidadDeTrabajo):
    def __init__(self, memoria: Memoria):
        self.memoria = memoria
        self.confirmadas = self.deshechas = 0
        self._fotos: list[dict | None] = []  # None: unida a la de fuera (no confirma ni deshace)

    async def __aenter__(self):
        self._fotos.append(None if self._fotos else self.memoria.foto())
        return self

    async def __aexit__(self, tipo, *_):
        foto = self._fotos.pop()
        if foto is None:
            return
        if tipo is None:
            self.confirmadas += 1
        else:
            self.memoria.restaurar(foto)
            self.deshechas += 1

    @asynccontextmanager
    async def savepoint(self):
        foto = self.memoria.foto()
        try:
            yield
        except BaseException:
            self.memoria.restaurar(foto)
            raise
