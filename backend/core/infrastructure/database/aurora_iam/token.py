# core/infrastructure/database/aurora_iam/token.py — la "contraseña" de Aurora con IAM (módulo 86)
"""Con autenticación IAM no hay contraseña: hay un token firmado (SigV4) con las credenciales del rol de la EC2.

Sirve 15 minutos para ABRIR una conexión; la que ya está abierta sigue después. Se calcula en local, sin llamar a
AWS (boto3 firma una URL con el host, el puerto y el usuario), así que se pide uno nuevo en cada conexión y no hace
falta guardarlo ni renovarlo. Las credenciales salen de la cadena de boto3: en la EC2, su *instance profile*."""

from functools import cache

import boto3
import certifi
from django.conf import settings


@cache
def _cliente_rds():
    return boto3.client("rds", region_name=settings.AWS_REGION)


def token_de_iam(host: str, puerto: int | str, usuario: str) -> str:
    return _cliente_rds().generate_db_auth_token(DBHostname=host, Port=int(puerto), DBUsername=usuario)


def opciones_tls() -> dict:
    """TLS verificado contra el host. El *internet access gateway* de Aurora presenta certificados de las Amazon
    Root CA, que vienen en el bundle de Mozilla de certifi. `sslrootcert=system` no vale con el psycopg binario:
    su libpq no encuentra los certificados del sistema."""
    return {"sslmode": "verify-full", "sslrootcert": certifi.where()}
