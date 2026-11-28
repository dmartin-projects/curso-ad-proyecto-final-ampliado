"""config/settings/prod.py en AWS (módulo 86): sin contraseñas ni claves, todo con el rol de la EC2.

Los ajustes de producción se leen una vez, al arrancar: se cargan en otro proceso con las variables que les daría el
servidor (las mismas del check --deploy del CI), y se mira lo que queda en DATABASES y STORAGES."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.tests import pki

BACKEND = Path(__file__).resolve().parents[2]
COMUNES = {
    "DJANGO_SETTINGS_MODULE": "config.settings.prod",
    "DJANGO_SECRET_KEY": "una-clave-larga-y-aleatoria-solo-para-este-test-0123456789",
    "DJANGO_ALLOWED_HOSTS": "api.gastos.example.com",
    "DJANGO_CSRF_TRUSTED_ORIGINS": "https://gastos.example.com",
    "FRONTEND_URL": "https://gastos.example.com",
    "OAUTH_ISSUER": "https://gastos.example.com/api/oauth",
    "IA_API_KEY": "x",
    "BANCO_WEBHOOK_SECRET": "x",
    "SMTP_HOST": "x",
    "SMTP_USER": "x",
    "SMTP_PASSWORD": "x",
    "OIDC_RSA_PRIVATE_KEY": "x",
    "MFA_CLAVES": "x",
    "SENTRY_DSN": "",
    "S3_BUCKET": "gastos-produccion",
    "CELERY_RABBITMQ_CONTRASENA": "x",  # módulo 122
}
LEER = """
import django, json
django.setup()
from django.conf import settings
d = settings.DATABASES["default"]
print(json.dumps({"engine": d["ENGINE"], "password": d["PASSWORD"], "options": d["OPTIONS"],
                  "s3": settings.STORAGES["default"]["OPTIONS"]}, default=str))
"""


def _ajustes(**variables):
    # Sin las variables del entorno de los tests (DATABASE_URL, S3_*…): solo lo que tendría el servidor
    entorno = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "S3_", "DB_", "DATABASE_"))}
    entorno |= COMUNES | variables
    salida = subprocess.run([sys.executable, "-c", LEER], cwd=BACKEND, env=entorno, capture_output=True, text=True)
    assert salida.returncode == 0, salida.stderr[-2000:]
    return json.loads(salida.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("pool", ["0", "4"])
def test_con_aurora_ni_contrasena_ni_tls_sin_verificar(pool):
    a = _ajustes(DB_IAM="true", DB_POOL_MAX=pool, DATABASE_URL="postgresql://gastos@aurora.example:5432/gastos")
    assert a["engine"] == "core.infrastructure.database.aurora_iam"
    assert a["password"] == ""
    assert a["options"]["sslmode"] == "verify-full" and a["options"]["sslrootcert"].endswith("cacert.pem")
    assert ("pool" in a["options"]) == (pool != "0")


def test_sin_db_iam_el_postgresql_de_siempre():
    a = _ajustes(DATABASE_URL="postgresql://gastos:clave@db:5432/gastos")
    assert a["engine"] == "django.db.backends.postgresql" and "sslmode" not in a["options"]


def test_s3_en_aws_sin_claves_ni_endpoint():
    """Vacías o ausentes, None: boto3 usa entonces el rol de la EC2 (y el endpoint de AWS de la región)."""
    a = _ajustes(DATABASE_URL="postgresql://gastos@db/gastos", S3_ACCESS_KEY="", S3_SECRET_KEY="")
    assert a["s3"]["access_key"] is None and a["s3"]["secret_key"] is None and a["s3"]["endpoint_url"] is None
    assert a["s3"]["region_name"] == "eu-west-1"


def test_s3_compatible_fuera_de_aws_con_sus_claves():
    a = _ajustes(
        DATABASE_URL="postgresql://gastos@db/gastos",
        S3_ENDPOINT_URL="https://cuenta.r2.cloudflarestorage.com",
        S3_ACCESS_KEY="ak",
        S3_SECRET_KEY="sk",
        S3_REGION="auto",
    )
    assert (a["s3"]["access_key"], a["s3"]["region_name"]) == ("ak", "auto")


def _arranca(**variables) -> subprocess.CompletedProcess:
    entorno = {
        k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "S3_", "DB_", "DATABASE_", "GASTOS_"))
    }
    entorno |= COMUNES | {"DATABASE_URL": "postgresql://gastos@db/gastos"} | variables
    return subprocess.run([sys.executable, "-c", LEER], cwd=BACKEND, env=entorno, capture_output=True, text=True)


SERVICIOS = [
    {"INFORMES_MAQUETADOR": "grpc"},
    {"INFORMES_MAQUETADOR": "sombra"},
    {"INFORMES_MAQUETADOR": "cola"},
    {"INFORMES_ESTADISTICAS_URL": "https://estadisticas-interno:8443"},
]
IDS = ["grpc", "sombra", "cola", "estadisticas"]


@pytest.mark.parametrize("variables", SERVICIOS, ids=IDS)
def test_sin_el_certificado_de_gastos_backend_no_llama_a_otros_servicios(variables, tmp_path):
    """Módulo 120: el maquetador y estadísticas, solo con mTLS. Sin los tres archivos, no arranca."""
    (tmp_path / "ca.crt").write_text("x")
    for directorio in ("/no/existe", str(tmp_path)):
        salida = _arranca(GASTOS_BACKEND_TLS_DIR=directorio, **variables)
        assert salida.returncode != 0 and "GASTOS_BACKEND_TLS_DIR" in salida.stderr
    assert "faltan tls.crt, tls.key" in salida.stderr


@pytest.mark.parametrize("variables", SERVICIOS, ids=IDS)
def test_con_el_certificado_de_gastos_backend_si(variables):
    assert _arranca(GASTOS_BACKEND_TLS_DIR=str(pki.directorio() / "backend"), **variables).returncode == 0


def test_estadisticas_solo_por_https():
    salida = _arranca(
        GASTOS_BACKEND_TLS_DIR=str(pki.directorio() / "backend"),
        INFORMES_ESTADISTICAS_URL="http://estadisticas-interno:8443",
    )
    assert salida.returncode != 0 and "INFORMES_ESTADISTICAS_URL: https://" in salida.stderr


def test_sin_llamar_a_otros_servicios_no_hace_falta_el_certificado():
    assert _arranca(GASTOS_BACKEND_TLS_DIR="/no/existe").returncode == 0


def test_sin_la_contrasena_de_celery_no_arranca():
    """Módulo 122: la web encola tareas; sin la contraseña de gastos-celery no podría (y el broker no tiene guest)."""
    salida = _arranca(GASTOS_BACKEND_TLS_DIR="/no/existe", CELERY_RABBITMQ_CONTRASENA="")
    assert salida.returncode != 0 and "CELERY_RABBITMQ_CONTRASENA" in salida.stderr


REDIRIGE = """
import django, json, sys
django.setup()
from django.http import HttpResponse
from django.middleware.security import SecurityMiddleware
from django.test import RequestFactory
from django.urls import resolve
seguridad = SecurityMiddleware(lambda peticion: HttpResponse("ok"))
directa = RequestFactory(HTTP_HOST="web:8000")  # por HTTP, sin X-Forwarded-Proto: no pasa por Caddy
estados = {}
for ruta in json.loads(sys.argv[1]):
    resolve(ruta)  # que la ruta exista: un 200 de una ruta que no es la del AS no probaría nada
    estados[ruta] = seguridad(directa.get(ruta)).status_code
print(json.dumps(estados))
"""


def _estados_por_http_directo(rutas: list[str]) -> dict[str, int]:
    entorno = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "S3_", "DB_", "DATABASE_"))}
    entorno |= COMUNES | {"DATABASE_URL": "postgresql://gastos@db/gastos"}
    salida = subprocess.run(
        [sys.executable, "-c", REDIRIGE, json.dumps(rutas)], cwd=BACKEND, env=entorno, capture_output=True, text=True
    )
    assert salida.returncode == 0, salida.stderr[-2000:]
    return json.loads(salida.stdout.strip().splitlines()[-1])


def test_lo_que_se_pide_por_la_red_interna_no_se_redirige_a_https():
    """Módulo 119: el token endpoint y el JWKS del AS se piden a http://web:8000 (OAUTH_TOKEN_URL_INTERNA, el
    OAUTH_JWKS_URL de estadísticas y el MAQUETADOR_JWKS_URL). Con SECURE_SSL_REDIRECT, un 301 a https://web:8000,
    donde no escucha nadie: httpx no lo sigue (token rechazado) y PyJWKClient sí (y falla el TLS)."""
    internas = ["/api/oauth/token/", "/api/oauth/.well-known/jwks.json", "/api/v1/auth/jwks/", "/health/live/"]
    internas.append("/api/oauth/introspect/")  # ejercicio 1 del 119: la introspección de estadísticas
    assert _estados_por_http_directo(internas) == dict.fromkeys(internas, 200)


def test_lo_demas_por_http_sigue_redirigiendose():
    """Solo esas rutas: el resto de la API (y el resto del AS) por HTTP directo, a HTTPS."""
    otras = ["/api/oauth/authorize/", "/api/oauth/revoke_token/", "/api/v1/auth/login/"]
    assert _estados_por_http_directo(otras) == dict.fromkeys(otras, 301)
