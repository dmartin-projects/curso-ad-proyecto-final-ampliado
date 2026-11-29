# estadisticas/infrastructure/database/sql/repositories/i_database_repository_sql.py — la base de los repositories
# SQL (módulo 89)
#
# El repository no abre sesiones: usa la de la transacción en la que está. Se la da su unidad de trabajo al empezar
# (UnidadDeTrabajoSQL.__aenter__), y solo a los repositories que el composition root le ha pasado: nada de buscarlos.
from sqlalchemy.ext.asyncio import AsyncSession


class IDatabaseRepositorySQL:
    _sesion: AsyncSession | None = None

    def set_session(self, sesion: AsyncSession) -> None:
        self._sesion = sesion

    @property
    def sesion(self) -> AsyncSession:
        if self._sesion is None:  # usado fuera de su unidad de trabajo: un error de montaje, no de datos
            raise RuntimeError(f"{type(self).__name__} sin sesión: úsalo dentro de su unidad de trabajo")
        return self._sesion
