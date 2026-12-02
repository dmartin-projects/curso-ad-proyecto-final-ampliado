"""Backend para las pruebas de punta a punta (Playwright, módulo 82): todo en un proceso, sin servicios externos.

DJANGO_SETTINGS_MODULE=config.settings.e2e uv run uvicorn config.asgi:application --port 8000
"""

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from core.infrastructure.security.claves_jwt import nueva_clave_privada, publica_de
from oauth.infrastructure.crypto.claves import nueva_clave_pem

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
ROOT_URLCONF = "config.urls_e2e"
DATABASES["default"]["NAME"] = env("E2E_DB_NAME", default="gastos_e2e")
ASISTENTE_SQL_PASSWORD = "gastos-asistente-sql-e2e"  # módulo 101: preparar_e2e se la pone al rol

STORAGES["default"] = {"BACKEND": "django.core.files.storage.FileSystemStorage"}
MEDIA_ROOT = BASE_DIR / "media-e2e"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}  # un solo proceso (uvicorn)
CELERY_TASK_ALWAYS_EAGER = True  # las tareas se ejecutan al encolarlas (en on_commit, tras responder)
CELERY_TASK_EAGER_PROPAGATES = False
# Con "eager" no hay countdown: la tarea agrupada se ejecutaría al PRINCIPIO de la ventana y los cambios
# de los 10 s siguientes se descartarían (un presupuesto creado y, justo después, el gasto que lo supera:
# el aviso no llegaría nunca). En E2E cada cambio lanza su tarea (módulo 82).
AGRUPAR_TAREAS = False
TASKS = {"default": {"BACKEND": "django.tasks.backends.immediate.ImmediateBackend", "QUEUES": ["default", "emails"]}}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}

# La "IA" es una vista de este mismo servidor que contesta como Chat Completions (config/urls_e2e.py)
IA_BASE_URL = "http://localhost:8000/e2e/ia/"
IA_API_KEY = "e2e"

# Módulo 97: el LLM del asistente, otra vista de este servidor (config/urls_e2e.py), con la forma de Chat Completions
ASISTENTE_BASE_URL = "http://localhost:8000/e2e/llm/"
GROQ_API_KEY = "e2e"
ASISTENTE_MODELOS_RESERVA = []

# Los tests entran muchas veces por minuto: el límite real de "login" (5/min, módulo 35) los haría fallar
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    **REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
    **{alcance: "1000/min" for alcance in ("login", "mfa", "passkey", "asistente", "enlace", "refresh", "social")},
}
EXIGIR_CASOS_DE_USO = True  # módulo 88: los E2E también fallan si algo escribe sin use case
# Módulo 90: el authorization server, en el origen de la app (como en producción, donde Vercel reenvía /api/*),
# y una clave de firma nueva en cada arranque
OAUTH_ISSUER = "http://localhost:4200/api/oauth"
OAUTH2_PROVIDER.update(urls_del_emisor(OAUTH_ISSUER))
OAUTH2_PROVIDER["OIDC_RSA_PRIVATE_KEY"] = nueva_clave_pem()
CLIENTE_DE_SERVICIO = cliente_de_servicio(OAUTH_ISSUER)  # módulo 119
# Módulo 91: Google y Apple son el proveedor OIDC falso (ghcr.io/navikt/mock-oauth2-server, compose.yaml: oidc), un
# emisor por proveedor. El "secreto" de Apple es un JWT ES256 firmado con una clave nueva en cada arranque
OIDC_FALSO = env("OIDC_FALSO", default="http://localhost:8089")
SOCIAL_LOGIN["google"] |= {"client_id": "gastos-e2e", "client_secret": "secreto-e2e", "emisor": f"{OIDC_FALSO}/google"}
SOCIAL_LOGIN["apple"] |= {
    "client_id": "com.example.gastos.web",
    "equipo": "EQUIPO1234",
    "clave_id": "CLAVE12345",
    "clave_privada": ec.generate_private_key(ec.SECP256R1())
    .private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    .decode(),
    "emisor": f"{OIDC_FALSO}/apple",
}
# Módulo 92: la clave del cifrado de los secretos TOTP. Fija y sin valor (solo E2E): preparar_e2e (que activa el MFA
# del personal, ejercicio 1) y uvicorn son dos procesos y tienen que leer lo mismo. Las passkeys, para el origen de la
# SPA (http://localhost:4200, rp_id localhost: WebAuthn admite http en localhost)
MFA_CLAVES = ["ZTJlLXNpbi12YWxvci1uaS1zZWNyZXRvLTAxMjM0NTY="]
ASISTENTE_EMBEDDINGS = ""  # módulo 100: la ayuda, solo por texto (el E2E prueba la app, no el modelo)
ASISTENTE_TEXT_TO_SQL = True  # módulo 101: la tool consultar_sql en el chat (el E2E prueba "Ver los datos")

# Módulo 85: una clave RSA nueva en cada arranque (cada worker de xdist, la suya); nada que configurar
SIMPLE_JWT["SIGNING_KEY"] = nueva_clave_privada()
SIMPLE_JWT["VERIFYING_KEY"] = publica_de(SIMPLE_JWT["SIGNING_KEY"])
