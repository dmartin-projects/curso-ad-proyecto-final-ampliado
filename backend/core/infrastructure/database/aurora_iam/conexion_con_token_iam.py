# core/infrastructure/database/aurora_iam/conexion_con_token_iam.py — la conexión que usa el pool (módulo 86)
import psycopg

from core.infrastructure.database.aurora_iam.token import token_de_iam


class ConexionConTokenIam(psycopg.Connection):
    """psycopg_pool abre conexiones cuando le hace falta, con los kwargs que recibió al crearse el pool. Un token en
    esos kwargs caducaría a los 15 minutos y, desde entonces, cada conexión nueva fallaría. Con esta clase como
    `connection_class` del pool, cada conexión lleva un token recién firmado."""

    @classmethod
    def connect(cls, conninfo: str = "", **kwargs):
        kwargs["password"] = token_de_iam(kwargs["host"], kwargs.get("port", 5432), kwargs["user"])
        return super().connect(conninfo, **kwargs)
