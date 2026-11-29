# estadisticas/infrastructure/database/versiones_borradas.py — los tombstones recuerdan su versión (módulo 89)
#
# Lo comparten los command repositories de movimientos y membresías: `anotar` al borrar y `sin_borrar_despues` en
# el INSERT de guardar, en la MISMA sentencia (INSERT … SELECT … WHERE NOT EXISTS), sin leer y luego escribir.
from sqlalchemy import ColumnElement, delete, exists, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from estadisticas.infrastructure.database.guardado import ejecutar_escritura
from estadisticas.infrastructure.database.models.version_borrada_model import VersionBorradaModel as V


async def anotar(sesion: AsyncSession, entidad: str, clave: str, version: int) -> None:
    """El tombstone, con su versión (si llegan dos, se queda la mayor)."""
    sentencia = insert(V).values(entidad=entidad, clave=clave, version=version)
    sentencia = sentencia.on_conflict_do_update(
        index_elements=[V.entidad, V.clave], set_={"version": func.greatest(V.version, sentencia.excluded.version)}
    )
    await ejecutar_escritura(sesion, sentencia)


def sin_borrar_despues(entidad: str, clave: str, version: int) -> ColumnElement[bool]:
    """La condición del INSERT: que no haya un tombstone de esa versión o posterior."""
    return ~exists().where(V.entidad == entidad, V.clave == clave, V.version >= version)


async def vaciar(sesion: AsyncSession, entidad: str) -> None:
    await sesion.execute(delete(V).where(V.entidad == entidad))
