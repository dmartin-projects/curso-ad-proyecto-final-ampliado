# estadisticas/infrastructure/database/sesiones.py — el motor y las sesiones de SQLAlchemy (módulos 85, 89 y 86)
from functools import cache, lru_cache

import boto3
import certifi
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from estadisticas.ajustes import Ajustes, ajustes


@cache
def _cliente_rds(region: str):
    return boto3.client("rds", region_name=region)


def _opciones_tls() -> dict:
    """El gateway de Aurora presenta certificados de las Amazon Root CA, que vienen en el bundle de certifi."""
    return {"sslmode": "verify-full", "sslrootcert": certifi.where()}


def crear_motor(a: Ajustes) -> Engine:
    # Módulo 86: con Aurora, TLS verificado y un token de IAM por conexión. connect_timeout: si Aurora estaba en
    # pausa (scale-to-zero), la primera conexión espera a que despierte
    conexion = {**_opciones_tls(), "connect_timeout": 10} if a.db_iam else {}
    # pool_pre_ping: si PostgreSQL se ha reiniciado, la conexión rota se descarta en vez de dar un error
    engine = create_engine(a.database_url, pool_pre_ping=True, pool_size=5, connect_args=conexion)
    if a.db_iam:

        @event.listens_for(engine, "do_connect")
        def con_token_de_iam(dialect, conn_rec, cargs, cparams):
            """Antes de CADA conexión nueva del pool. El token sirve 15 minutos para abrir una conexión: en la URL
            caducaría, y desde entonces cada conexión nueva fallaría."""
            cparams["password"] = _cliente_rds(a.aws_region).generate_db_auth_token(
                DBHostname=cparams["host"], Port=int(cparams.get("port", 5432)), DBUsername=cparams["user"]
            )

    return engine


@lru_cache
def motor() -> Engine:
    return crear_motor(ajustes())


def sesion() -> Session:
    return sessionmaker(motor(), expire_on_commit=False)()
