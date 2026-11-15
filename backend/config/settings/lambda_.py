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
SSM_PREFIJO = env("SSM_PREFIJO", default="")  # /gastos/produccion
if SSM_PREFIJO:  # en AWS. En los tests, los ponen ellos
    globals().update(parametros_de_ssm(SSM_PREFIJO, ["IA_API_KEY", "TICKETS_LAMBDA_SECRETO"], region=AWS_REGION))  # noqa: F405
