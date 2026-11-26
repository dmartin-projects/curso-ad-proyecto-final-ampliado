"""Los ajustes de la Lambda que lee los tickets (módulo 86b): Django sin base de datos ni Redis.

La Lambda usa el MISMO código que el worker de Celery (el lector de Tesseract, el extractor de la IA y su circuit
breaker), que lee settings. Pero no toca la base de datos ni S3: lo que necesita se lo da la API. Así su rol de IAM
solo puede leer sus dos secretos de SSM, y una Lambda comprometida no llega a los datos."""

import os

# base.py exige estas; aquí no se usan (no hay sesiones, ni JWT, ni base de datos)
os.environ.setdefault("DJANGO_SECRET_KEY", "sin-uso-en-la-lambda")
os.environ.setdefault("DATABASE_URL", "sqlite://:memory:")

from core.infrastructure.secretos.parametros_ssm import parametros_de_ssm  # noqa: E402

from .base import *  # noqa: E402, F403
from .base import env  # noqa: E402

DEBUG = False
DATABASES = {}  # ni una consulta: si algo lo intentara, ImproperlyConfigured
# El circuit breaker de la IA cuenta los fallos en la caché: en memoria, por instancia de la Lambda (cada una tiene
# el suyo, como cada worker de Celery tendría el suyo si no compartieran Redis)
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

TICKETS_API_URL = env("TICKETS_API_URL", default="")  # el origen de la API: https://api.gastos.example.com
SSM_PREFIJO = env("SSM_PREFIJO", default="")  # /gastos/produccion/backend (módulo 120: los de Django)
SECRETOS = ["IA_API_KEY", "TICKETS_LAMBDA_SECRETO"]
if TICKETS_LAMBDA_AUTENTICACION == "oauth":  # noqa: F405 — ejercicio 3 del 119: su clave, no el secreto compartido
    SECRETOS = ["IA_API_KEY", "TICKETS_LAMBDA_CLAVE_OAUTH"]
if SSM_PREFIJO:  # en AWS. En los tests, los ponen ellos
    globals().update(parametros_de_ssm(SSM_PREFIJO, SECRETOS, region=AWS_REGION))  # noqa: F405
# Ejercicio 3 del 119: la Lambda como cliente de servicio (tickets-lambda). El token, del authorization server por su
# URL pública (OAUTH_ISSUER: pasa por Vercel, como cualquier cliente de fuera); la API, directa (Caddy: /api/v1/interno)
CLIENTE_DE_SERVICIO = {
    "client_id": env("TICKETS_LAMBDA_CLIENT_ID", default="tickets-lambda"),
    "clave": globals().get(
        "TICKETS_LAMBDA_CLAVE_OAUTH", env.str("TICKETS_LAMBDA_CLAVE_OAUTH", multiline=True, default="")
    ),
    "emisor": OAUTH_ISSUER,  # noqa: F405
    "token_url": f"{OAUTH_ISSUER}/token/",  # noqa: F405
}
