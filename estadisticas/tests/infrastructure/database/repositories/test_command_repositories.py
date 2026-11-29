"""Contract tests (módulo 89): los MISMOS tests contra los command repositories de SQLAlchemy y contra los fakes.

Los tests de los use cases se fían de los fakes. Si un fake se porta distinto que PostgreSQL (deja que una
versión vieja pise a una nueva, no deshace un savepoint, acepta un importe que no cabe…), esos tests mienten.
Aquí se comprueba que no.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from estadisticas.domain.bo.membresia import Membresia
from estadisticas.domain.bo.movimiento import Movimiento
from estadisticas.domain.exceptions.evento_invalido_exception import EventoInvalidoException
from estadisticas.infrastructure.database.models.membresia_model import MembresiaModel
from estadisticas.infrastructure.database.models.movimiento_model import MovimientoModel
from estadisticas.infrastructure.database.models.progreso_model import ProgresoModel
from estadisticas.infrastructure.database.repositories.membresia_command_repository_sql import (
    MembresiaCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.movimiento_command_repository_sql import (
    MovimientoCommandRepositorySQL,
)
from estadisticas.infrastructure.database.repositories.progreso_command_repository_sql import (
    ProgresoCommandRepositorySQL,
)
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import sesion
from estadisticas.infrastructure.database.sql.unidad_de_trabajo_sql import UnidadDeTrabajoSQL
from tests.fakes.mundo import Mundo

MARCA = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)


@dataclass
class Entorno:
    uow: object
    movimientos: object
    membresias: object
    progreso: object
    importes: Callable[[], dict[int, Decimal]]  # lo que hay guardado, leído por fuera del repositorio
    roles: Callable[[], dict[tuple[int, int], str]]
    progresos: Callable[[], dict[tuple[str, int], int]]


pytestmark = pytest.mark.anyio  # los repositories son async


@pytest.fixture(params=["memoria", "sql"])
def e(request) -> Entorno:
    if request.param == "memoria":
        m = Mundo()
        return Entorno(
            m.uow,
            m.movimientos,
            m.membresias,
            m.progreso,
            lambda: {pk: x.importe for pk, x in m.memoria.movimientos.items()},
            lambda: {k: x.rol for k, x in m.memoria.membresias.items()},
            lambda: {k: offset for k, (offset, _) in m.memoria.progreso.items()},
        )
    request.getfixturevalue("motor_asincrono")  # el de los repositories, iniciado como en el lifespan
    movimientos, membresias = MovimientoCommandRepositorySQL(), MembresiaCommandRepositorySQL()
    progreso = ProgresoCommandRepositorySQL()

    def leer(*columnas):
        with sesion() as otra:  # otra sesión: solo ve lo CONFIRMADO
            return otra.execute(select(*columnas)).all()

    return Entorno(
        UnidadDeTrabajoSQL(movimientos, membresias, progreso),
        movimientos,
        membresias,
        progreso,
        lambda: dict(leer(MovimientoModel.id, MovimientoModel.importe)),
        lambda: {(h, u): r for h, u, r in leer(MembresiaModel.hogar_id, MembresiaModel.usuario_id, MembresiaModel.rol)},
        lambda: {(t, p): o for t, p, o in leer(ProgresoModel.topic, ProgresoModel.particion, ProgresoModel.offset)},
    )


def mov(pk: int = 7, importe: str = "-10.00", version: int = 1) -> Movimiento:
    return Movimiento(pk, 1, 1, date(2026, 10, 1), Decimal(importe), None, None, "manual", True, version)


async def test_solo_gana_una_version_mas_nueva(e):
    async with e.uow:
        assert await e.movimientos.guardar(mov(importe="-10.00", version=5)) is True
        assert await e.movimientos.guardar(mov(importe="-12.50", version=6)) is True
        assert await e.movimientos.guardar(mov(importe="-12.50", version=6)) is False  # el mismo, otra vez
        assert await e.movimientos.guardar(mov(importe="-99.00", version=2)) is False  # uno viejo que llega tarde
    assert e.importes() == {7: Decimal("-12.50")}


async def test_borrar_solo_con_una_version_mas_nueva(e):
    async with e.uow:
        await e.movimientos.guardar(mov(version=5))
        assert await e.movimientos.eliminar(7, version=3) is False  # tombstone viejo: no borra lo nuevo
        assert await e.movimientos.eliminar(7, version=6) is True
        assert await e.movimientos.eliminar(7, version=6) is False  # repetido
        assert await e.movimientos.eliminar(8, version=1) is False  # no existía
    assert e.importes() == {}


async def test_un_mensaje_anterior_que_llega_despues_de_su_tombstone_no_resucita_nada(e):
    """El borrado recuerda su versión: v3 llega tarde (dos relays, una reconstrucción a medias) y se ignora."""
    async with e.uow:
        await e.movimientos.guardar(mov(version=1))
        assert await e.movimientos.eliminar(7, version=5) is True
        assert await e.movimientos.guardar(mov(importe="-99.00", version=3)) is False
        assert await e.movimientos.eliminar(8, version=4) is False  # el tombstone de algo que aún no ha llegado…
        assert await e.movimientos.guardar(mov(8, version=2)) is False  # …también cuenta
        assert await e.membresias.eliminar(1, 5, version=6) is False
        assert await e.membresias.guardar(Membresia(1, 5, "admin", 4)) is False
        assert await e.membresias.guardar(Membresia(1, 5, "lector", 7)) is True  # una versión posterior, sí
    assert e.importes() == {} and e.roles() == {(1, 5): "lector"}


async def test_membresias(e):
    async with e.uow:
        assert await e.membresias.guardar(Membresia(1, 5, "lector", 1)) is True
        assert await e.membresias.guardar(Membresia(1, 5, "admin", 2)) is True
        assert await e.membresias.guardar(Membresia(1, 5, "lector", 1)) is False
        await e.membresias.guardar(Membresia(1, 6, "lector", 3))
        assert await e.membresias.eliminar(1, 6, version=1) is False
    assert e.roles() == {(1, 5): "admin", (1, 6): "lector"}
    async with e.uow:
        assert await e.membresias.eliminar(1, 6, version=4) is True
    assert e.roles() == {(1, 5): "admin"}


async def test_progreso_por_particion(e):
    async with e.uow:
        await e.progreso.guardar("t", 0, 10, MARCA)
        await e.progreso.guardar("t", 1, 3, MARCA)
        await e.progreso.guardar("t", 0, 11, MARCA)
    assert e.progresos() == {("t", 0): 11, ("t", 1): 3}


async def test_lo_que_no_cabe_es_un_evento_invalido_y_el_savepoint_deshace_solo_eso(e):
    async with e.uow:
        await e.movimientos.guardar(mov(1))
        with pytest.raises(EventoInvalidoException):
            async with e.uow.savepoint():
                await e.movimientos.guardar(mov(2))  # dentro del savepoint: se deshace con él
                await e.movimientos.guardar(mov(3, importe="99999999999.00"))  # Numeric(12, 2): no cabe
        await e.movimientos.guardar(mov(4))  # la transacción sigue viva
    assert set(e.importes()) == {1, 4}


async def test_la_unidad_de_trabajo_deshace_todo(e):
    with pytest.raises(RuntimeError):
        async with e.uow:
            await e.movimientos.guardar(mov(1))
            await e.membresias.guardar(Membresia(1, 5, "lector", 1))
            await e.progreso.guardar("t", 0, 1, MARCA)
            raise RuntimeError("algo falla antes de confirmar")
    assert (e.importes(), e.roles(), e.progresos()) == ({}, {}, {})


async def test_una_unidad_de_trabajo_dentro_de_otra_se_une_a_ella(e):
    """La de dentro no confirma: confirma la de fuera. Si la de fuera falla, se deshace también lo de dentro."""
    with pytest.raises(RuntimeError):
        async with e.uow:
            async with e.uow:
                await e.movimientos.guardar(mov(1))
            raise RuntimeError("falla la de fuera, después de terminar la de dentro")
    assert e.importes() == {}


async def test_vaciar(e):
    async with e.uow:
        await e.movimientos.guardar(mov(1))
        await e.membresias.guardar(Membresia(1, 5, "lector", 1))
        await e.progreso.guardar("t", 0, 1, MARCA)
    async with e.uow:
        await e.movimientos.vaciar()
        await e.membresias.vaciar()
        await e.progreso.vaciar()
    assert (e.importes(), e.roles(), e.progresos()) == ({}, {}, {})


async def test_sesiones_cerradas_sql(motor_asincrono):
    """Módulo 92: se recuerdan hasta que caducan sus tokens; la tabla olvida sola las que ya no hacen falta."""
    from datetime import timedelta

    from estadisticas.infrastructure.database.repositories.sesion_cerrada_command_repository_sql import (
        SesionCerradaCommandRepositorySQL,
    )
    from estadisticas.infrastructure.database.repositories.sesion_cerrada_query_service_sql import (
        SesionCerradaQueryServiceSQL,
    )

    ahora = datetime.now(UTC)
    repositorio = SesionCerradaCommandRepositorySQL()
    async with UnidadDeTrabajoSQL(repositorio):
        await repositorio.guardar("vieja", ahora - timedelta(minutes=1))  # sus tokens ya han caducado
        await repositorio.guardar("abc", ahora + timedelta(minutes=10))
        await repositorio.guardar("abc", ahora + timedelta(minutes=5))  # otro cierre: se queda la fecha mayor
        await repositorio.guardar("otra", ahora + timedelta(minutes=10))  # y al guardar se borra la vieja
    consultas = SesionCerradaQueryServiceSQL()
    async with UnidadDeTrabajoSQL(consultas):  # otra transacción: solo ve lo CONFIRMADO
        assert await consultas.cerrada("abc") and not await consultas.cerrada("vieja")
        assert not await consultas.cerrada("nunca")
    from estadisticas.infrastructure.database.models.sesion_cerrada_model import SesionCerradaModel

    with sesion() as otra:
        assert sorted(otra.scalars(select(SesionCerradaModel.sid))) == ["abc", "otra"]
