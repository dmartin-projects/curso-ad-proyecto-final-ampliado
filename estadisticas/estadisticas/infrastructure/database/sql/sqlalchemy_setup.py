# estadisticas/infrastructure/database/sql/sqlalchemy_setup.py — los motores de SQLAlchemy (módulos 85, 86 y 89)
#
# El ASÍNCRONO es el de los use cases. Nunca se crea al importar: lo crea quien arranca el proceso, con iniciar() (el
# lifespan de la API, el consumidor, los comandos), y lo cierra con cerrar(). Así sus conexiones son del event loop que
# las usa, y un test puede iniciar otro con otra configuración.
# El SÍNCRONO queda para lo que no tiene event loop: Alembic y los tests, que preparan y miran las tablas con él.
import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache, lru_cache

import boto3
import certifi
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.ext import asyncio as sqlalchemy_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker

from estadisticas.ajustes import Ajustes, ajustes

_motor: AsyncEngine | None = None
_sesiones: async_sessionmaker[AsyncSession] | None = None


@cache
def _cliente_rds(region: str):
    return boto3.client("rds", region_name=region)


def _opciones_tls() -> dict:
    """El gateway de Aurora presenta certificados de las Amazon Root CA, que vienen en el bundle de certifi."""
    return {"sslmode": "verify-full", "sslrootcert": certifi.where()}


def _opciones_de_conexion(a: Ajustes) -> dict:
    # Módulo 86: con Aurora, TLS verificado y un token de IAM por conexión. connect_timeout: si Aurora estaba en
    # pausa (scale-to-zero), la primera conexión espera a que despierte
    return {**_opciones_tls(), "connect_timeout": 10} if a.db_iam else {}


def _con_token_de_iam(engine: Engine, a: Ajustes) -> None:
    """Módulo 86: antes de CADA conexión nueva del pool, un token de IAM como contraseña. El token sirve 15 minutos
    para abrir una conexión: en la URL caducaría, y desde entonces cada conexión nueva fallaría. Los eventos son del
    motor síncrono: en el asíncrono, de su `sync_engine`, el que lleva dentro."""

    @event.listens_for(engine, "do_connect")
    def con_token_de_iam(dialect, conn_rec, cargs, cparams):
        cparams["password"] = _cliente_rds(a.aws_region).generate_db_auth_token(
            DBHostname=cparams["host"], Port=int(cparams.get("port", 5432)), DBUsername=cparams["user"]
        )


# ── El motor asíncrono: los use cases ──
def crear_motor_asincrono(a: Ajustes) -> AsyncEngine:
    """La misma DATABASE_URL que el síncrono: con create_async_engine, `postgresql+psycopg` elige solo la variante
    asíncrona de psycopg 3. pool_pre_ping: si PostgreSQL se ha reiniciado, la conexión rota se descarta."""
    # Por el módulo y no `from … import create_async_engine`: con OpenTelemetry activo, su instrumentor ha envuelto
    # sqlalchemy.ext.asyncio.create_async_engine, y así el motor sale con un span por consulta (telemetria.py)
    engine = sqlalchemy_asyncio.create_async_engine(
        a.database_url, pool_pre_ping=True, pool_size=5, connect_args=_opciones_de_conexion(a)
    )
    if a.db_iam:
        _con_token_de_iam(engine.sync_engine, a)
    return engine


def iniciar(a: Ajustes | None = None) -> None:
    """Crea el motor del proceso. expire_on_commit=False: tras un commit, los objetos cargados se siguen pudiendo
    leer; con True, el siguiente acceso a un atributo iría a la base de datos sin `await` (MissingGreenlet)."""
    global _motor, _sesiones
    _motor = crear_motor_asincrono(a or ajustes())
    _sesiones = async_sessionmaker(_motor, expire_on_commit=False)


async def cerrar() -> None:
    """Cierra las conexiones del pool (al parar la API, el consumidor o un comando)."""
    global _motor, _sesiones
    if _motor is not None:
        await _motor.dispose()
    _motor = _sesiones = None


def fabrica_de_sesiones() -> async_sessionmaker[AsyncSession]:
    if _sesiones is None:
        raise RuntimeError("La base de datos no está iniciada: falta sqlalchemy_setup.iniciar() al arrancar")
    return _sesiones


@contextmanager
def bucle_con_base_de_datos() -> Iterator[asyncio.Runner]:
    """Para los procesos sin event loop (el consumidor, los comandos): UN event loop para todo el proceso, con el motor
    iniciado. `bucle.run(caso.ejecutar(…))` ejecuta un use case y vuelve; entre una vez y otra, el pool sigue abierto
    y sus conexiones son de este mismo loop."""
    with asyncio.Runner() as bucle:
        iniciar()
        try:
            yield bucle
        finally:
            bucle.run(cerrar())


# ── El motor síncrono: Alembic y los tests ──
def crear_motor(a: Ajustes) -> Engine:
    engine = create_engine(a.database_url, pool_pre_ping=True, pool_size=5, connect_args=_opciones_de_conexion(a))
    if a.db_iam:
        _con_token_de_iam(engine, a)
    return engine


@lru_cache
def motor() -> Engine:
    return crear_motor(ajustes())


def sesion() -> Session:
    return sessionmaker(motor(), expire_on_commit=False)()
