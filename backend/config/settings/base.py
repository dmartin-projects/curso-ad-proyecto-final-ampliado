"""Ajustes comunes a todos los entornos."""

import re
from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

from core.infrastructure.rabbitmq.conexion import opciones_tls
from core.infrastructure.rabbitmq.conexion import url as url_amqp
from core.infrastructure.security.claves_jwt import publica_de

BASE_DIR = Path(__file__).resolve().parent.parent.parent
env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
# Rotar la clave sin invalidar al instante sesiones, enlaces de recuperación… (módulos 29 y 67, runbook)
SECRET_KEY_FALLBACKS = env.list("DJANGO_SECRET_KEY_FALLBACKS", default=[])
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

DJANGO_APPS = [
    "daphne",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]
TERCEROS = [
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "channels",
    "django_celery_beat",
    "django_tasks_db",
    "axes",  # bloqueo por intentos de login (módulo 29)
    "oauth2_provider",  # módulo 90: Gastos como authorization server (OAuth 2.1 + OpenID Connect)
]
PROPIAS = [
    "core",
    "usuarios",
    "hogares",
    "finanzas",
    "tickets",
    "importaciones",
    "notificaciones",
    "informes",
    "backoffice",
    "eventos",  # módulo 85: outbox → Kafka
    "oauth",  # módulo 90: clientes, scopes, login y consentimiento del authorization server
    "asistente",  # Parte 7: el agente de IA
]
INSTALLED_APPS = DJANGO_APPS + TERCEROS + PROPIAS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "core.infrastructure.logging.request_id.request_id_middleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "oauth.infrastructure.web.middleware.sesion_vigente.SesionVigente",  # módulo 92: la sesión del authorization server, viva
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",  # el último: cambia la respuesta de un login bloqueado
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Módulo 90: los templates del authorization server viven con su adapter de entrada (oauth/infrastructure/web)
        "DIRS": [BASE_DIR / "templates", BASE_DIR / "oauth" / "infrastructure" / "web" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
# Módulo 101: el text-to-SQL del asistente se conecta a la MISMA base de datos con OTRO usuario: un rol que solo lee
# unas columnas y, por Row Level Security, solo las filas de un hogar (asistente/migrations/0005_consultas_sql.py).
# En Aurora (módulo 86), producción y staging comparten clúster y los roles son del clúster entero: cada entorno con
# su rol (gastos_staging_asistente_sql, §9). El nombre acaba dentro del SQL de las migraciones: solo letras y _.
ASISTENTE_SQL_USUARIO = env("ASISTENTE_SQL_USUARIO", default="gastos_asistente_sql")
if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", ASISTENTE_SQL_USUARIO):
    raise ImproperlyConfigured(f"ASISTENTE_SQL_USUARIO no es un nombre de rol válido: {ASISTENTE_SQL_USUARIO!r}")
# Solo sin IAM (desarrollo, tests, E2E): en Aurora (DB_IAM, módulo 86) el rol entra con un token, como la app
ASISTENTE_SQL_PASSWORD = env("ASISTENTE_SQL_PASSWORD", default="")
# Módulo 86: con Aurora no hay contraseñas. Todos los usuarios, también este rol, entran con un token de IAM
DB_IAM = env.bool("DB_IAM", default=False)
AWS_REGION = env("AWS_REGION", default="eu-west-1")

AUTH_USER_MODEL = "usuarios.Usuario"
# El de axes, el primero: cuenta los fallos y rechaza a los bloqueados antes de mirar la contraseña
AUTHENTICATION_BACKENDS = ["axes.backends.AxesStandaloneBackend", "django.contrib.auth.backends.ModelBackend"]
# ── Bloqueo por intentos fallidos de login (módulo 29, django-axes) ──
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)  # se desbloquea solo; antes, con axes_reset_username
# Por email E IP: con solo el email, cualquiera bloquearía desde fuera la cuenta de otro
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True  # entrar bien pone el contador a cero
AXES_USERNAME_CALLABLE = "core.infrastructure.security.bloqueo_de_logins.usuario_del_intento"
AXES_CLIENT_IP_CALLABLE = "core.infrastructure.security.bloqueo_de_logins.ip_del_cliente"
AXES_LOCKOUT_CALLABLE = "core.infrastructure.security.bloqueo_de_logins.respuesta_de_bloqueo"
IP_NUM_PROXIES = env.int("IP_NUM_PROXIES", default=0)  # 1 detrás de Caddy (prod.py)
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es"
LANGUAGES = [("es", _("Español")), ("en", _("Inglés"))]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default='"Gastos" <no-responder@gastos.example>')
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:4200")

# ── Caché, Channels, Celery ──
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://localhost:6379/1"),
        "KEY_PREFIX": "gastos",
    }
}
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        # socket_timeout > 5: con redis-py 8 un WebSocket sin mensajes se cae cada 5 s (ver nota)
        "CONFIG": {
            "hosts": [{"address": env("REDIS_CHANNELS_URL", default="redis://localhost:6379/2"), "socket_timeout": 10}]
        },
    }
}
# ── WebSocket con el frontend en Vercel (módulo 86) ──
# Vercel no hace de proxy de WebSockets: el navegador abre el socket DIRECTAMENTE contra la API. Por eso
# la URL pública viaja en el ticket (WS_URL) y el Origin que llega es el de Vercel, no el de la API.
# Sin configurar (desarrollo, E2E, tests): el mismo host que la página y orígenes = ALLOWED_HOSTS.
# La misma lista vale para el refresh y el logout de la cookie (DesdeLaWeb): solo desde una página de Gastos.
WS_URL = env("WS_URL", default="")  # wss://api.gastos.tudominio.com/ws/notificaciones/
WS_ORIGENES = env.list("WS_ORIGENES", default=[])  # orígenes exactos: https://gastos.tudominio.com
# Las previews de UN proyecto de Vercel: https://<proyecto>-<9 letras o cifras>-<equipo>.vercel.app (staging)
VERCEL_PREVIEW_PROYECTO = env("VERCEL_PREVIEW_PROYECTO", default="")
VERCEL_PREVIEW_EQUIPO = env("VERCEL_PREVIEW_EQUIPO", default="")
# El broker (RabbitMQ, con TLS y el usuario de Celery): CELERY_BROKER_URL y CELERY_BROKER_USE_SSL, más abajo (módulo 122)
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_SERIALIZER = CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_WORKER_HIJACK_ROOT_LOGGER = False  # el worker usa nuestro LOGGING (con request_id)
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 270
CELERY_TASK_DEFAULT_QUEUE = "default"
# Módulo 107: el asistente, en su cola: un análisis de un minuto no espera detrás de una importación (ni al revés)
CELERY_TASK_ROUTES = {
    "tickets.tasks.*": {"queue": "ocr"},
    "asistente.tasks.indexar_documento": {"queue": "ocr"},  # módulo 100b: extraer el texto (y OCR) de un documento
    # El resto del asistente; indexar_documento sigue en "ocr": el nombre exacto gana al comodín
    "asistente.tasks.*": {"queue": "asistente"},
}
# el resto (importaciones…) va a "default"
# Tareas periódicas (módulo 78). Con el DatabaseScheduler de django-celery-beat se copian a la BD al
# arrancar Beat y se pueden pausar desde el backoffice (módulo 79). Horas en CELERY_TIMEZONE (Europe/Madrid).
CELERY_BEAT_SCHEDULE = {
    "purgar-claves-idempotencia": {  # módulo 39
        "task": "core.tasks.purgar_claves_idempotencia",
        "schedule": crontab(minute=0, hour=3),
    },
    "informes-mensuales": {  # cada hora: la tarea decide en qué zonas horarias son ya las 7:00 del día 1
        "task": "informes.tasks.generar_informes_mensuales",
        "schedule": crontab(minute=0),
    },
    "informes-barrer-encargos": {  # módulo 122: los encargos al maquetador sin respuesta (el timeout de la saga)
        "task": "informes.tasks.barrer_encargos",
        "schedule": crontab(minute="*/5"),
    },
    "limpiar-resultados-de-tareas": {
        "task": "core.tasks.limpiar_resultados_de_tareas",
        "schedule": crontab(minute=30, hour=3),
    },
    "limpiar-eventos-publicados": {  # módulo 85
        "task": "eventos.tasks.limpiar_eventos_publicados",
        "schedule": crontab(minute=45, hour=3),
    },
    "rescatar-importaciones-atascadas": {  # módulo 75: lo mismo con los extractos
        "task": "importaciones.tasks.rescatar_importaciones_atascadas",
        "schedule": crontab(minute="7-59/15"),
    },
    "rescatar-tickets-atascados": {  # módulo 74: lo que se quedó en pendiente o procesando sin nadie
        "task": "tickets.tasks.rescatar_tickets_atascados",
        "schedule": crontab(minute="*/15"),
    },
    "purgar-conversaciones": {  # módulo 107: la retención del asistente
        "task": "asistente.tasks.purgar_conversaciones",
        "schedule": crontab(minute=15, hour=4),
    },
    "barrer-archivos-del-asistente": {  # módulo 107: lo que dejan en S3 un hogar o una cuenta borrados
        "task": "asistente.tasks.barrer_archivos",
        "schedule": crontab(minute=45, hour=4),
    },
}

# core/infrastructure/tasks/agrupar.py: throttle de tareas repetidas (módulo 76). Solo se desactiva en E2E.
AGRUPAR_TAREAS = True

TASKS = {"default": {"BACKEND": "django_tasks_db.DatabaseBackend", "QUEUES": ["default", "emails"]}}

# ── DRF ──
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # El JWT de simplejwt; desde el módulo 92, el access de una sesión cerrada se rechaza ya (no a los 10 min)
        "usuarios.infrastructure.api.authentication.jwt_con_sesion.JWTConSesion",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser", "rest_framework.parsers.MultiPartParser"],
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.URLPathVersioning",
    "DEFAULT_VERSION": "v1",
    "ALLOWED_VERSIONS": ["v1"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.infrastructure.api.pagination.paginacion_estandar.PaginacionEstandar",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "login": "5/min",
        "registro": "5/hour",
        "recuperar": "3/hour",
        # Lo que se hace con un enlace del correo (completar el registro, la contraseña nueva) y el refresh: el token
        # del enlace no se adivina, pero sin límite cada intento cuesta un hash de contraseña
        "enlace": "10/hour",
        "refresh": "60/min",
        "errores_cliente": "30/min",  # los informes de Angular (módulo 51)
        "subidas": "60/hour",
        "informes": "10/hour",  # generar un informe bajo demanda (módulo 78)
        "vista_previa": "30/hour",  # módulo 118: un PDF al momento (1-2 s de CPU cada uno)
        "social": "20/min",  # módulo 91: empezar un inicio de sesión con un proveedor
        "mfa": "10/min",  # módulo 92: el segundo factor y el step-up (además del bloqueo por cuenta)
        "passkey": "20/min",  # módulo 92: entrar con una passkey (cada reto se guarda en Redis)
        "asistente": "20/min",  # módulo 97: cada pregunta cuesta tokens (las cuotas por plan, módulo 98)
    },
    "EXCEPTION_HANDLER": "core.infrastructure.api.exceptions.manejador_errores.manejador_errores",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}
# Módulo 85: RS256. Django firma con la privada; el servicio de estadísticas comprueba con la pública, que no
# sirve para fabricar tokens. Una línea con \n (manage.py generar_clave_jwt); vacía, check y spectacular arrancan
JWT_PRIVATE_KEY = env.str("JWT_PRIVATE_KEY", multiline=True, default="")
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    # Módulo 92: el refresh rotado deja de valer porque su Sesion ya recuerda otro (refresh_jti), y uno reutilizado
    # cierra la sesión: la lista negra de simplejwt (que guardaba cada refresh entero en la BD) ya no hace falta
    "BLACKLIST_AFTER_ROTATION": False,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "RS256",
    "SIGNING_KEY": JWT_PRIVATE_KEY,
    "VERIFYING_KEY": publica_de(JWT_PRIVATE_KEY),
    # el access vale para las dos APIs, y cada una exige la suya: un token de otra audiencia no sirve
    "AUDIENCE": ["gastos-api", "gastos-estadisticas"],
    "ISSUER": env("JWT_ISSUER", default="gastos"),
    "AUTH_HEADER_TYPES": ("Bearer",),
    # el token lleva un hash de la contraseña: al cambiarla, los access ya emitidos dejan de valer
    "CHECK_REVOKE_TOKEN": True,
}
JWT_REFRESH_COOKIE = {
    "key": "refresh",
    "path": "/api/v1/auth/",
    "httponly": True,
    "secure": not DEBUG,
    "samesite": "Strict",
}
# ── OAuth 2.1 y OpenID Connect: Gastos como authorization server (módulo 90) ──
# La SPA NO usa esto para su propio login (sigue con el JWT de arriba): es para OTRAS aplicaciones (el CLI, la app
# móvil, el agente de la Parte 7) que actúan en nombre de un usuario, y para servicios (client credentials).
# El emisor es la URL pública: en producción, la del dominio de la app (Vercel reenvía /api/* a Django).
OAUTH_ISSUER = env("OAUTH_ISSUER", default="http://localhost:8000/api/oauth")
LOGIN_URL = "/api/oauth/login/"  # el login del authorization server (páginas de Django), no el de la SPA
# Su sesión de Django (y su cookie CSRF) solo viajan a /api/oauth/: la API nunca las recibe
SESSION_COOKIE_PATH = CSRF_COOKIE_PATH = "/api/oauth/"
# El modelo Application de django-oauth-toolkit es "swappable": la migración de oauth (ClienteOAuth) lo referencia
# por este ajuste, que tiene que existir aunque usemos el de serie
OAUTH2_PROVIDER_APPLICATION_MODEL = "oauth2_provider.Application"
# Módulo 123: y el AccessToken, por la auditoría del token exchange (IntercambioDeToken.token)
OAUTH2_PROVIDER_ACCESS_TOKEN_MODEL = "oauth2_provider.AccessToken"


def urls_del_emisor(emisor: str) -> dict:
    """Lo que depende de la URL pública del authorization server (e2e.py y prod.py la cambian: lo vuelven a aplicar)."""
    return {
        "OIDC_ISS_ENDPOINT": emisor,
        # Ejercicio 3 (device flow): adónde va la persona a escribir el código; con él ya puesto, para un QR
        "OAUTH_DEVICE_VERIFICATION_URI": f"{emisor}/device/",
        "OAUTH_DEVICE_VERIFICATION_URI_COMPLETE": f"{emisor}/device/?user_code={{user_code}}",
    }


OAUTH2_PROVIDER = {
    "OIDC_ENABLED": True,
    **urls_del_emisor(OAUTH_ISSUER),
    # La clave privada que firma los ID tokens (RS256); la pública, en el JWKS. `manage.py generar_clave_oidc`
    "OIDC_RSA_PRIVATE_KEY": env.str("OIDC_RSA_PRIVATE_KEY", multiline=True, default=""),
    # Ejercicio 2: las claves que ya no firman (o todavía no), pero se publican en el JWKS: rotar sin cortes (runbook)
    "OIDC_RSA_PRIVATE_KEYS_INACTIVE": [
        clave.replace("\\n", "\n") for clave in env.list("OIDC_RSA_PRIVATE_KEYS_INACTIVE", default=[])
    ],
    "OIDC_RESPONSE_TYPES_SUPPORTED": ["code"],  # solo authorization code: ni implicit ni hybrid
    # Módulo 119: private_key_jwt (RFC 7523), el de los servicios con claves (ValidadorGastos.authenticate_client)
    "OIDC_TOKEN_ENDPOINT_AUTH_METHODS_SUPPORTED": [
        "client_secret_basic",
        "client_secret_post",
        "private_key_jwt",
        "none",
    ],
    "OAUTH2_GRANT_TYPES_SUPPORTED": [
        "authorization_code",
        "refresh_token",
        "client_credentials",
        "urn:ietf:params:oauth:grant-type:device_code",  # ejercicio 3
        "urn:ietf:params:oauth:grant-type:token-exchange",  # módulo 123 (RFC 8693): ServidorGastos lo registra
    ],
    "DEVICE_FLOW_INTERVAL": 5,  # segundos entre consultas del dispositivo (más deprisa: slow_down)
    "OAUTH2_RESPONSE_TYPES_SUPPORTED": ["code"],
    "SCOPES": {
        "openid": _("Saber quién eres (tu identificador en Gastos)"),
        "profile": _("Ver tu nombre, tu idioma y tu zona horaria"),
        "email": _("Ver tu email"),
        "gastos:leer": _("Ver los movimientos, las cuentas y el resumen de tus hogares"),
        "gastos:escribir": _("Apuntar movimientos en tus hogares"),
        "operaciones:leer": _("Ver el estado de las colas y los procesos (solo servicios internos)"),
        # Módulo 119: Django (gastos-backend) llamando a los otros servicios de Gastos
        "maquetador:maquetar": _("Pedir el PDF de un informe al maquetador (solo servicios internos)"),
        "estadisticas:informes": _("Leer el resumen del informe de un hogar en estadísticas (solo servicios internos)"),
        # Ejercicios del 119
        "estadisticas:purgar": _("Borrar las estadísticas de un hogar (solo servicios internos)"),
        "introspection": _("Preguntar si un token sigue vivo (RFC 7662; solo resource servers internos)"),
        "tickets:leer": _("Reclamar y entregar la lectura de un ticket (solo la Lambda de los tickets)"),
        # Ejercicio 1 del 121: el relay se identifica ante Kafka con un token de client credentials (OAUTHBEARER)
        "kafka:producir": _("Publicar los eventos en Kafka (solo el relay)"),
    },
    "SCOPES_BACKEND_CLASS": "oauth.infrastructure.server.scopes_por_cliente.ScopesPorCliente",
    "OAUTH2_VALIDATOR_CLASS": "oauth.infrastructure.server.validador_gastos.ValidadorGastos",
    "ACCESS_TOKEN_GENERATOR": "oauth.infrastructure.server.generadores_de_tokens.generar_access_token",
    "REFRESH_TOKEN_GENERATOR": "oauth.infrastructure.server.generadores_de_tokens.generar_refresh_token",
    # Módulo 119: el servidor de oauthlib (el de OIDC) con la vida de los tokens de servicio (OAUTH_TOKEN_DE_SERVICIO_…)
    "OAUTH2_SERVER_CLASS": "oauth.infrastructure.server.servidor_gastos.ServidorGastos",
    "AUTHORIZATION_CODE_EXPIRE_SECONDS": 60,  # el code vive segundos: se canjea al momento
    "ACCESS_TOKEN_EXPIRE_SECONDS": 600,  # 10 min, como el de la SPA
    "ID_TOKEN_EXPIRE_SECONDS": 600,
    "REFRESH_TOKEN_EXPIRE_SECONDS": 30 * 24 * 3600,  # 30 días SIN USARSE (cada uso lo rota y empieza de nuevo)
    "ROTATE_REFRESH_TOKEN": True,
    "REFRESH_TOKEN_REUSE_PROTECTION": True,  # un refresh token reutilizado revoca toda su familia (RFC 9700 §4.14)
    "REFRESH_TOKEN_GRACE_PERIOD_SECONDS": 0,
    "PKCE_REQUIRED": True,  # todos los clientes, también los confidenciales (OAuth 2.1)
    "REQUEST_APPROVAL_PROMPT": "force",  # el consentimiento, siempre
    # http solo para las redirect URIs de loopback de las apps nativas (RFC 8252): lo exige el dominio
    # (oauth/domain/services/redirect_uris.py), no esta lista. Sin comodines: comparación exacta.
    "ALLOWED_REDIRECT_URI_SCHEMES": ["https", "http"],
    "ALLOW_URI_WILDCARDS": False,
    # RFC 9700 (OAuth 2.0 Security BCP): todo lo que django-oauth-toolkit 3.4 deja activar ya (en la 4.0, por defecto)
    "COMPLIANT_BCP_RFC9700_IMPLICIT_GRANT": True,  # implicit: rechazado
    "COMPLIANT_BCP_RFC9700_PASSWORD_GRANT": True,  # password: rechazado
    "COMPLIANT_BCP_RFC9700_PKCE_METHOD": True,  # solo S256 (nada de "plain")
    "COMPLIANT_BCP_RFC9700_ACCESS_TOKEN_TRANSPORT": True,  # el token, en la cabecera; nunca en la URL
    "COMPLIANT_BCP_RFC9700_AUTHZ_RESPONSE_ISS": True,  # `iss` en la respuesta de /authorize (RFC 9207: mix-up)
    "COMPLIANT_BCP_RFC9700_TOKEN_STORAGE": True,  # en la BD, solo el hash de cada token
    "COMPLIANT_BCP_RFC9700_REFRESH_TOKEN": True,
    "COMPLIANT_BCP_RFC9700_REDIRECT_URI_MATCHING": True,
    "COMPLIANT_BCP_RFC9700_PKCE_REQUIRED": True,
}


def cliente_de_servicio(emisor: str) -> dict:
    """Módulo 119: Django como CLIENTE de servicio (gastos-backend) para llamar al maquetador y a estadísticas. Lo que
    depende del emisor (e2e.py y prod.py lo cambian: lo vuelven a aplicar)."""
    return {
        "client_id": env("GASTOS_BACKEND_CLIENT_ID", default="gastos-backend"),
        # La clave PRIVADA con la que firma sus aserciones (private_key_jwt). En el servidor solo está la pública. En
        # AWS, de SSM como las demás (/gastos/<entorno>/GASTOS_BACKEND_CLAVE_OAUTH): manage.py generar_clave_de_servicio
        "clave": env.str("GASTOS_BACKEND_CLAVE_OAUTH", multiline=True, default=""),
        "emisor": emisor,  # el `aud` de sus aserciones: el issuer, no la URL del token endpoint (RFC 10070)
        # Adónde pide el token: el token endpoint por la red interna (en producción, http://web:8000/api/oauth/token/)
        "token_url": env("OAUTH_TOKEN_URL_INTERNA", default=f"{emisor}/token/"),
    }


CLIENTE_DE_SERVICIO = cliente_de_servicio(OAUTH_ISSUER)
# Módulo 120: y su certificado de cliente para mTLS (ca.crt, tls.crt y tls.key, de infra/ca/crear.py). En desarrollo,
# el de la CA de desarrollo (infra/local/ca/, fuera del repositorio: uv run infra/ca/crear.py desarrollo); en
# producción, /run/tls (compose.prod.yaml lo monta desde SSM)
GASTOS_BACKEND_TLS_DIR = env(
    "GASTOS_BACKEND_TLS_DIR", default=str(BASE_DIR.parent / "infra" / "local" / "ca" / "backend")
)

# Módulo 119: lo que vive un token de servicio (un JWT: el resource server no pregunta, así que no se entera de una
# revocación; con 5 minutos, uno robado sirve poco). Los demás, ACCESS_TOKEN_EXPIRE_SECONDS
OAUTH_TOKEN_DE_SERVICIO_SEGUNDOS = 300
# Ejercicio 1 del 123: los clientes cuyo token exchange es SUPLANTACIÓN (impersonation) y no delegación: el token sale
# sin `act`, como si lo hubiera pedido la persona. Vacío: ninguno (y así se queda; es para ver la diferencia)
OAUTH_INTERCAMBIO_SUPLANTACION = frozenset(env.list("OAUTH_INTERCAMBIO_SUPLANTACION", default=[]))
# Ejercicio 1 del 120 (RFC 8705 + 9440): el secreto con el que el proxy interno que termina el mTLS del token endpoint
# demuestra que la cabecera Client-Cert es suya (X-Proxy-Interno). Por la IP no se puede: con FORWARDED_ALLOW_IPS="*"
# (86), REMOTE_ADDR sale de X-Forwarded-For. Vacío: de nadie (los tokens no se ligan a un certificado)
OAUTH_CLIENT_CERT_SECRETO = env("OAUTH_CLIENT_CERT_SECRETO", default="")

# ── Social login: Gastos como cliente (Relying Party) de Google, GitHub y Apple (módulo 91) ──
# Un proveedor aparece en el login solo si tiene client_id. Su redirect URI, la que se registra en su consola, es
# {FRONTEND_URL}/api/v1/auth/social/<proveedor>/vuelta/ (el dominio de la app: Vercel reenvía /api/* a Django).
# En local y en los E2E, un proveedor OIDC falso (compose.yaml: oidc) hace de Google y de Apple.
SOCIAL_LOGIN = {
    "google": {
        "client_id": env("GOOGLE_CLIENT_ID", default=""),
        "client_secret": env("GOOGLE_CLIENT_SECRET", default=""),
        "emisor": env("GOOGLE_EMISOR", default="https://accounts.google.com"),
    },
    "github": {
        "client_id": env("GITHUB_CLIENT_ID", default=""),
        "client_secret": env("GITHUB_CLIENT_SECRET", default=""),
        "web": env("GITHUB_WEB", default="https://github.com"),
        "api": env("GITHUB_API", default="https://api.github.com"),
    },
    "apple": {
        "client_id": env("APPLE_SERVICES_ID", default=""),  # el Services ID: com.tudominio.gastos.web
        "equipo": env("APPLE_TEAM_ID", default=""),
        "clave_id": env("APPLE_KEY_ID", default=""),
        "clave_privada": env.str("APPLE_PRIVATE_KEY", multiline=True, default=""),  # el .p8, en una línea con \n
        "emisor": env("APPLE_EMISOR", default="https://appleid.apple.com"),
    },
    "microsoft": {  # ejercicio 1: Microsoft Entra ID, cuentas personales y de empresa (el endpoint `common`)
        "client_id": env("MICROSOFT_CLIENT_ID", default=""),
        "client_secret": env("MICROSOFT_CLIENT_SECRET", default=""),
        "emisor": env("MICROSOFT_EMISOR", default="https://login.microsoftonline.com/common/v2.0"),
    },
}
SOCIAL_LOGIN_SEGUNDOS = 600  # lo que puede tardar la persona en el proveedor (la transacción y su cookie)

# ── MFA, passkeys, step-up y sesiones (módulo 92) ──
# Las claves (Fernet) que cifran los secretos TOTP en la base de datos: cifra la primera, descifran todas (rotación:
# docs/runbook.md). `manage.py generar_clave_mfa`. Sin ellas no se puede activar el MFA.
MFA_CLAVES = env.list("MFA_CLAVES", default=[])
MFA_PENDIENTE_SEGUNDOS = 300  # entre la contraseña (o el proveedor) y el segundo factor
REAUTENTICACION_SEGUNDOS = 300  # una acción sensible exige haberse autenticado hace menos de esto (step-up)
# El rp_id de WebAuthn: por defecto, el host de FRONTEND_URL (las passkeys quedan atadas a ese dominio). El origen que
# se comprueba en cada ceremonia es el de FRONTEND_URL
WEBAUTHN_RP_ID = env("WEBAUTHN_RP_ID", default="")

SPECTACULAR_SETTINGS = {
    "TITLE": "API Gastos",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v[0-9]",
    # dos modelos con un campo "estado" de opciones distintas: nombres explícitos para sus enums
    "ENUM_NAME_OVERRIDES": {
        "EstadoTicketEnum": "tickets.models.Ticket.Estado",
        "EstadoImportacionEnum": "importaciones.models.Importacion.Estado",
        # Módulo 97: dos campos "rol" con valores distintos (el de una membresía y el de un mensaje del chat)
        "RolEnum": "hogares.models.Membresia.Rol",
        "RolMensajeEnum": "asistente.infrastructure.api.v1.serializers.mensaje_serializer.ROLES",
        # Módulo 103: el mismo 👍/👎 en la valoración y en el mensaje que la lleva: un único tipo
        "ValorDeValoracionEnum": "asistente.infrastructure.api.v1.serializers.valoracion_serializer.VALORES",
        # Módulo 100b: el "tipo" de un documento (contrato, factura…) no es el de un movimiento ni el de un archivo
        "TipoDeDocumentoEnum": "asistente.infrastructure.api.v1.serializers.documento_serializer.TIPOS",
        "VisibilidadDeDocumentoEnum": "asistente.infrastructure.api.v1.serializers.documento_serializer.VISIBILIDADES",
    },
}

ACCESS_LOG = {"handlers": ["consola"], "filters": ["sin_sondas"], "propagate": False}
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "core.infrastructure.logging.request_id.RequestIdFilter"},
        "sin_sondas": {"()": "core.infrastructure.logging.sin_sondas_de_salud.SinSondasDeSalud"},
    },
    "formatters": {
        "texto": {"format": "{asctime} {levelname} {name} [{request_id}] [{traza}] {message}", "style": "{"},
        # Módulo 124: con el span y el trabajo en curso, y los nombres de los otros servicios (trace_id, span_id). En
        # el registro se siguen llamando traza y span: el log que sale por OTLP ya lleva su trace_id y su span_id, y
        # un atributo con el mismo nombre los pisaría en Loki
        "json": {
            "()": "pythonjsonlogger.json.JsonFormatter",
            "fmt": "%(asctime)s %(levelname)s %(name)s %(request_id)s %(traza)s %(span)s %(trabajo_id)s %(message)s",
            "rename_fields": {"traza": "trace_id", "span": "span_id"},
        },
    },
    "handlers": {
        "consola": {
            "class": "logging.StreamHandler",
            "formatter": env("LOG_FORMAT", default="texto"),
            "filters": ["request_id"],
        }
    },
    "root": {"handlers": ["consola"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "httpx": {"level": "WARNING"},
        "httpx2": {"level": "WARNING"},  # el fork de httpx que usa el SDK de OpenAI (Parte 7): una línea por petición
        "weasyprint": {"level": "WARNING"},  # registra cada paso de cada PDF en INFO
        "fontTools": {"level": "WARNING"},
        # Una línea por petición, sin las sondas de salud que van bien (módulos 30 y 83). Con el handler y
        # propagate explícitos: dictConfig QUITA los handlers que el logger ya tuviera (los que pone
        # uvicorn o runserver) y, sin ellos, el access log desaparece entero. Así, además, sale con el
        # mismo formato que el resto (JSON en producción)
        "django.server": ACCESS_LOG,
        "django.channels.server": ACCESS_LOG,
        "uvicorn.access": ACCESS_LOG,
        "gunicorn.access": ACCESS_LOG,
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ── Tickets: OCR + IA (módulo 74) ──
# Cualquier API compatible con Chat Completions de OpenAI. Por defecto, Gemini; en local, Ollama:
# IA_BASE_URL=http://localhost:11434/v1/  IA_MODELO=<un modelo multimodal descargado>  IA_API_KEY=ollama
IA_BASE_URL = env("IA_BASE_URL", default="https://generativelanguage.googleapis.com/v1beta/openai/")
IA_API_KEY = env("IA_API_KEY", default="")
IA_MODELO = env("IA_MODELO", default="gemini-3.8-flash")
IA_TIMEOUT = env.float("IA_TIMEOUT", default=30.0)
TICKETS_UMBRAL_CONFIANZA = env.float("TICKETS_UMBRAL_CONFIANZA", default=0.8)
TICKETS_TAMANO_MAXIMO = 10 * 1024 * 1024  # 10 MB
# Módulo 86b: quién lee los tickets. "celery" (el worker con Tesseract de la misma máquina) o "sqs" (una cola SQS que
# lee una Lambda, que devuelve lo leído a la API firmando con TICKETS_LAMBDA_SECRETO)
TICKETS_COLA = env("TICKETS_COLA", default="celery")
TICKETS_SQS_URL = env("TICKETS_SQS_URL", default="")
TICKETS_LAMBDA_SECRETO = env("TICKETS_LAMBDA_SECRETO", default="")  # sin él, la API de la Lambda no deja entrar a nadie
# Ejercicio 3 del 119: cómo se identifica la Lambda ante la API. hmac (la firma de arriba) u oauth (client credentials
# con private_key_jwt: el cliente tickets-lambda, scope tickets:leer, con su clave en TICKETS_LAMBDA_CLAVE_OAUTH)
TICKETS_LAMBDA_AUTENTICACION = env("TICKETS_LAMBDA_AUTENTICACION", default="hmac")

# ── Asistente: el agente de IA (Parte 7) ──
# Cualquier API compatible con Chat Completions. Por defecto, Groq (capa gratuita; la clave: console.groq.com/keys).
# En local, sin clave ni límites: ASISTENTE_BASE_URL=http://localhost:11434/v1 (Ollama) y un modelo con tools.
ASISTENTE_BASE_URL = env("ASISTENTE_BASE_URL", default="https://api.groq.com/openai/v1")
GROQ_API_KEY = env("GROQ_API_KEY", default="")  # con otro proveedor compatible (ASISTENTE_BASE_URL), su clave
# Módulo 106: la clave de Anthropic, para los modelos "claude-…" (en ASISTENTE_MODELO, la reserva o el auxiliar). Aparte:
# se puede usar Claude de principal y Groq de reserva
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
ASISTENTE_MODELO = env("ASISTENTE_MODELO", default="openai/gpt-oss-120b")
ASISTENTE_TIMEOUT = env.float("ASISTENTE_TIMEOUT", default=30.0)  # segundos por intento
# Módulo 94: si el principal no está disponible (o se ha quedado sin cuota), estos, en orden. En Groq, cada modelo
# tiene su propia cuota: el de reserva suele estar libre cuando el principal devuelve 429.
ASISTENTE_MODELOS_RESERVA = env.list("ASISTENTE_MODELOS_RESERVA", default=["openai/gpt-oss-20b"])
# Módulo 97: el modelo de las tareas fáciles (títulos; resúmenes en el 99): más rápido, más barato y con su propia cuota
ASISTENTE_MODELO_AUXILIAR = env("ASISTENTE_MODELO_AUXILIAR", default="openai/gpt-oss-20b")
ASISTENTE_SEGUNDOS_POR_PREGUNTA = env.float("ASISTENTE_SEGUNDOS_POR_PREGUNTA", default=60.0)
# Tokens (entrada + salida) por pregunta; pasados, la siguiente vuelta es la última (Limites.max_tokens_por_pregunta).
# Con la capa gratuita de Groq (8.000 por minuto), una pregunta que pasa de aquí deja sin cuota a las demás del minuto
ASISTENTE_TOKENS_POR_PREGUNTA = env.int("ASISTENTE_TOKENS_POR_PREGUNTA", default=10000)
# Lo que puede escribir el modelo en cada vuelta, razonamiento incluido (Limites.max_tokens_por_vuelta)
ASISTENTE_TOKENS_POR_VUELTA = env.int("ASISTENTE_TOKENS_POR_VUELTA", default=4096)
# Módulo 95: los servicios externos de las tools (sin clave). Configurables para los tests y por si cambian de sitio
ASISTENTE_FRANKFURTER_URL = env("ASISTENTE_FRANKFURTER_URL", default="https://api.frankfurter.dev/v1/")
ASISTENTE_EUROSTAT_URL = env(
    "ASISTENTE_EUROSTAT_URL", default="https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
)
ASISTENTE_NAGER_URL = env("ASISTENTE_NAGER_URL", default="https://date.nager.at/api/v3/")
# Dólares por millón de tokens: entrada, salida (con el razonamiento) y entrada desde la caché. Los publicados en
# console.groq.com/docs/models en octubre de 2026. Un modelo que no esté aquí sale con "coste desconocido".
ASISTENTE_PRECIOS_REVISADOS = "2026-10"  # el mes en que se copiaron de las páginas de precios (el check avisa a los 6)
ASISTENTE_PRECIOS = {
    "openai/gpt-oss-120b": ("0.15", "0.60", "0.075"),
    # Módulo 106: los de Anthropic (platform.claude.com/docs/en/about-claude/pricing, octubre de 2026). Haiku 5.5, el de
    # las peticiones de hasta 100.000 tokens (más largas cuestan 5 veces más). El cuarto, escribir en la caché de 5
    # minutos (1,25 veces la entrada): lo escrito no se cobra como entrada normal
    "claude-opus-5-5": ("4", "20", "0.20", "5"),
    "claude-sonnet-5-5": ("2", "10", "0.10", "2.50"),
    "claude-haiku-5-5": ("0.10", "0.50", "0.01", "0.125"),
    "openai/gpt-oss-20b": ("0.075", "0.30", "0.037"),
    "qwen/qwen3.8-27b": ("0.80", "4.00", "0.80"),  # ejercicio 2 (sin precio de caché publicado: el de entrada)
}
# Módulo 99: tokens (estimados) de conversación sin resumir a partir de los que se resume lo antiguo (con el modelo
# auxiliar, en una tarea de Celery). Por debajo de la ventana (3.000): se resume antes de tener que quitar nada
ASISTENTE_TOKENS_PARA_RESUMIR = env.int("ASISTENTE_TOKENS_PARA_RESUMIR", default=1500)
# Módulo 100: el modelo de embeddings de la búsqueda en la ayuda (fastembed, local). Vacío: sin vectores (solo
# búsqueda por texto). Se descarga la primera vez a la caché; en producción, al construir la imagen
ASISTENTE_EMBEDDINGS = env(
    "ASISTENTE_EMBEDDINGS", default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
ASISTENTE_EMBEDDINGS_CACHE = env("ASISTENTE_EMBEDDINGS_CACHE", default=str(BASE_DIR / ".cache" / "embeddings"))
# Módulo 101: la tool consultar_sql (text-to-SQL) en el chat. Apagada por defecto: las tools hacen lo mismo con menos
# riesgo (el módulo 101 lo mide); se enciende para comparar, o para preguntas que ninguna tool contesta
ASISTENTE_TEXT_TO_SQL = env.bool("ASISTENTE_TEXT_TO_SQL", default=False)
ASISTENTE_SQL_FILAS = 200  # como mucho, por consulta (la interfaz); al modelo, 50
ASISTENTE_SQL_SEGUNDOS = 2  # statement_timeout: una consulta que tarda más es una consulta mal hecha
ASISTENTE_SQL_COSTE_MAXIMO = 100_000  # ejercicio 2 del 101: el coste estimado (EXPLAIN) a partir del que ni se ejecuta
# Módulo 102: el clasificador de prompt injection para el texto de terceros (tickets, extractos, adjuntos), en el mismo
# proveedor (Groq). Vacío: sin clasificador (las demás defensas siguen). El umbral: la puntuación desde la que se retira
ASISTENTE_DETECTOR_INYECCION = env("ASISTENTE_DETECTOR_INYECCION", default="meta-llama/llama-prompt-guard-2-86m")
ASISTENTE_UMBRAL_INYECCION = env.float("ASISTENTE_UMBRAL_INYECCION", default=0.5)
# Módulo 104: MCP. La URI canónica del servidor MCP de Gastos (la que los clientes piden con `resource` al autorizar y
# la que tiene que llevar el token), bajo /api como el resto: en producción, {FRONTEND_URL}/api/mcp
ASISTENTE_MCP_URL = env("ASISTENTE_MCP_URL", default="http://localhost:8000/api/mcp")
# Los servidores MCP de OTROS de los que el agente usa tools: [{"nombre", "url", "token", "aprobadas": {tool: huella}}]
# (manage.py huellas_mcp para aprobar). El token de cada uno, el que ESE servidor emite: nunca el de la persona
ASISTENTE_MCP_SERVIDORES = env.json("ASISTENTE_MCP_SERVIDORES", default=[])
# Lo que pueden ocupar, JUNTAS, las tools de fuera en cada llamada al modelo (estimados: las ~20 del chat suman unos 3.500)
ASISTENTE_MCP_TOKENS_REMOTAS = env.int("ASISTENTE_MCP_TOKENS_REMOTAS", default=1500)


# Ejercicio 1 del 104: llamadas por minuto al servidor MCP, por persona y cliente
ASISTENTE_MCP_LLAMADAS_POR_MINUTO = env.int("ASISTENTE_MCP_LLAMADAS_POR_MINUTO", default=60)
# Módulo 107: el interruptor. false: el chat y el análisis contestan 503 y la interfaz lo dice (el resto de la app,
# igual). Para un incidente de seguridad, un gasto que se dispara o un proveedor que cambia sus condiciones
ASISTENTE_ACTIVO = env.bool("ASISTENTE_ACTIVO", default=True)
# Módulo 107: la retención (RGPD). Las conversaciones que nadie toca en estos días se borran, con sus archivos. El
# aviso de privacidad lo dice; quien quiera guardarlas más, las descarga en Markdown (97, §8.1)
ASISTENTE_RETENCION_DIAS = env.int("ASISTENTE_RETENCION_DIAS", default=365)
# Ejercicio 2 del 105: los tokens de todo un análisis del mes (orquestador y especialistas); se para al pasarlo
ASISTENTE_ANALISIS_MAX_TOKENS = env.int("ASISTENTE_ANALISIS_MAX_TOKENS", default=60_000)
# Ejercicio 2 del 100b: cuántos documentos puede tener un hogar (cada uno es CPU al indexarlo y espacio en el almacén)
ASISTENTE_MAX_DOCUMENTOS = env.int("ASISTENTE_MAX_DOCUMENTOS", default=100)
# Módulo 98: el proveedor, como lo nombran las convenciones GenAI de OpenTelemetry (gen_ai.provider.name)
ASISTENTE_PROVEEDOR = env("ASISTENTE_PROVEEDOR", default="groq")
# Las cuotas de cada plan: tokens al día por persona (entrada + salida) y dólares al mes por hogar. Una pregunta del chat
# gasta entre 3.000 y 15.000 tokens (módulo 96), unos 6.000 una normal: el básico da para unas 13 al día por persona.
ASISTENTE_PLANES = {
    "basico": {"tokens_dia_persona": 80_000, "coste_mes_hogar": "0.50"},
    "plus": {"tokens_dia_persona": 400_000, "coste_mes_hogar": "5.00"},
}

# ── Importación de extractos (módulo 75) ──
IMPORTACION_TAMANO_MAXIMO = 5 * 1024 * 1024  # 5 MB
IMPORTACION_TAMANO_LOTE = 500  # filas por tarea del chord
IMPORTACION_DIAS_CONCILIACION = 3  # un gasto manual o de ticket y la fila del banco pueden diferir unos días

# ── Informes: quién hace el PDF (módulo 118) ──
# local: WeasyPrint en este proceso (módulo 78). grpc: el servicio maquetador (contratos/gastos/maquetador/v1). Es el
# strangler fig: el mismo port (IMaquetador) con dos adapters, y se cambia de uno a otro sin tocar los use cases.
# sombra (ejercicio 1): los dos, y se comparan. cola (módulo 122): el informe del día 1 y el que se pide se ENCARGAN al
# maquetador por RabbitMQ (comando y respuesta, con el outbox) y la vista previa, con una persona delante, va por gRPC.
INFORMES_MAQUETADOR = env("INFORMES_MAQUETADOR", default="local")
MAQUETADOR_GRPC_DESTINO = env("MAQUETADOR_GRPC_DESTINO", default="localhost:50051")
# Módulo 119: la audiencia del maquetador, el `resource` para el que se pide su token (el `aud` que él comprueba)
MAQUETADOR_AUDIENCIA = env("MAQUETADOR_AUDIENCIA", default="https://maquetador.gastos.internal")

# ── Informes: el encargo por la cola (módulo 122) ──
# Cuánto se espera la respuesta del maquetador antes de reenviar el encargo (el barrido de Beat, cada 5 minutos), y
# cuántos envíos tiene un trabajo antes de darlo por FALLIDO. Un PDF tarda 1-2 s: 10 minutos sin respuesta es que algo
# se ha parado (el maquetador, el relay, el consumidor de respuestas), no que vaya lento. El encargo caduca a la vez
# (su `expiration`): el maquetador no gasta CPU en uno que Django ya ha reenviado
INFORMES_ENCARGO_TIMEOUT = env.float("INFORMES_ENCARGO_TIMEOUT", default=600.0)
INFORMES_ENCARGO_INTENTOS = env.int("INFORMES_ENCARGO_INTENTOS", default=2)
# Ejercicio 1 del 122: firmar cada encargo (un JWS en la cabecera x-firma, con la clave de gastos-backend del 119) para
# que el maquetador lo compruebe con el JWKS de gastos-backend, además de fiarse del broker
INFORMES_FIRMAR_ENCARGOS = env.bool("INFORMES_FIRMAR_ENCARGOS", default=False)
# Ejercicio 2 del 122, la saga de timeout completa: cada reintento espera `FACTOR` veces más que el anterior (con 2:
# 10 min, 20, 40…) y la saga entera tiene un plazo desde el primer envío (6 h; vacío, sin plazo). Con los valores de
# arriba (2 intentos, factor 1) es el barrido del módulo
INFORMES_ENCARGO_FACTOR = env.float("INFORMES_ENCARGO_FACTOR", default=1.0)
INFORMES_ENCARGO_PLAZO = env.float("INFORMES_ENCARGO_PLAZO", default=6 * 3600) or None

# ── Informes: la sección de estadísticas (módulo 119) ──
# El servicio de estadísticas, por REST y con el token de gastos-backend (el endpoint interno, no el de la SPA). Sin URL,
# el informe no lleva la sección; con ella y el servicio caído, la lleva como una nota («no estaban disponibles»).
# El endpoint interno solo se sirve con mTLS (módulo 120), en su propio proceso: en desarrollo, https://localhost:8443
# (python -m estadisticas.interno en dev); en producción, por la red interna (https://estadisticas-interno:8443)
INFORMES_ESTADISTICAS_URL = env("INFORMES_ESTADISTICAS_URL", default="")
ESTADISTICAS_AUDIENCIA = env("ESTADISTICAS_AUDIENCIA", default="https://estadisticas.gastos.internal")
INFORMES_ESTADISTICAS_TIMEOUT = env.float("INFORMES_ESTADISTICAS_TIMEOUT", default=2.0)  # una sección, no el informe
# Deadlines: la vista previa tiene una persona esperando (8 s en total; unos 2 para reunir los datos); el worker, no
MAQUETADOR_GRPC_TIMEOUT_VISTA_PREVIA = env.float("MAQUETADOR_GRPC_TIMEOUT_VISTA_PREVIA", default=6.0)
MAQUETADOR_GRPC_TIMEOUT = env.float("MAQUETADOR_GRPC_TIMEOUT", default=60.0)
# Ejercicio 1 del 118, INFORMES_MAQUETADOR=sombra: vale el PDF local y el del maquetador se compara. Qué parte de los
# informes se comparan (1.0: todos)
MAQUETADOR_SOMBRA_MUESTREO = env.float("MAQUETADOR_SOMBRA_MUESTREO", default=1.0)

# ── Eventos: outbox → Kafka (módulo 85) ──
KAFKA_BOOTSTRAP_SERVERS = env("KAFKA_BOOTSTRAP_SERVERS", default="localhost:9092")


def credenciales_kafka() -> tuple[str, str, str, str]:
    """Módulo 121: SASL_SSL con SCRAM-SHA-512 y un usuario por proceso. El relay (KAFKA_USUARIO, KAFKA_CONTRASENA: en
    producción, solo en su contenedor, .env.relay) y crear_topics, que es el administrador (KAFKA_ADMIN_*: solo en el
    contenedor kafka-admin). La web y los workers no tienen ninguna. Sin valores por defecto: el relay y crear_topics no
    arrancan sin las suyas (eventos/infrastructure/messaging/kafka.py). En desarrollo, las de infra/local/kafka/
    (dev.py)."""
    return (
        env("KAFKA_USUARIO", default=""),
        env("KAFKA_CONTRASENA", default=""),
        env("KAFKA_ADMIN_USUARIO", default=""),
        env("KAFKA_ADMIN_CONTRASENA", default=""),
    )


def leer_kafka_de_desarrollo(*archivos: str) -> None:
    """Las credenciales de desarrollo (uv run infra/kafka/aprovisionar.py desarrollo), fuera del repositorio. Lo que ya
    esté en el entorno (o en .env) manda."""
    for archivo in archivos:
        ruta = BASE_DIR.parent / "infra" / "local" / "kafka" / archivo
        if ruta.is_file():
            environ.Env.read_env(ruta)


KAFKA_USUARIO, KAFKA_CONTRASENA, KAFKA_ADMIN_USUARIO, KAFKA_ADMIN_CONTRASENA = credenciales_kafka()
# La CA con la que se comprueba el certificado del broker: la interna del 120 (el ca.crt de gastos-backend)
KAFKA_CA = env("KAFKA_CA", default=str(Path(GASTOS_BACKEND_TLS_DIR) / "ca.crt"))
# Ejercicio 1 del 121: el relay con SASL/OAUTHBEARER en vez de SCRAM. Su identidad es la de gastos-backend (el cliente
# del 119, con private_key_jwt): un JWT de client credentials con `aud` = KAFKA_OAUTH_AUDIENCIA, que el broker comprueba
# con el JWKS del authorization server. Sin contraseña de Kafka: la rotación es la de las claves del 119
KAFKA_SASL_MECANISMO = env("KAFKA_SASL_MECANISMO", default="SCRAM-SHA-512")
KAFKA_OAUTH_AUDIENCIA = env("KAFKA_OAUTH_AUDIENCIA", default="https://kafka.gastos.internal")
# ── RabbitMQ (módulo 122): Celery y los comandos entre servicios ──
# Solo TLS (5671) con el certificado de la CA interna, y un usuario por proceso. El broker no tiene usuario guest ni
# escucha en claro (infra/rabbitmq/). En desarrollo, en localhost (compose.yaml); en producción, rabbitmq
RABBITMQ_HOST = env("RABBITMQ_HOST", default="localhost")
RABBITMQ_PUERTO = env.int("RABBITMQ_PUERTO", default=5671)
# La CA con la que se comprueba el certificado del broker: la interna del 120 (el ca.crt de gastos-backend)
RABBITMQ_CA = env("RABBITMQ_CA", default=str(Path(GASTOS_BACKEND_TLS_DIR) / "ca.crt"))


def credenciales_rabbitmq() -> dict[str, tuple[str, str]]:
    """Las de cada proceso, sin valores por defecto para las contraseñas: un proceso sin la suya no se conecta.
    - Celery (todos los procesos de Django: la web y Beat encolan, los workers leen): gastos-celery, en el vhost "/".
    - El relay del outbox (publica los encargos): gastos-comandos, en /servicios. En producción, solo en .env.relay.
    - escuchar_respuestas_maquetador: gastos-respuestas, en /servicios. En producción, solo en .env.respuestas.
    En desarrollo, las de infra/local/rabbitmq/ (dev.py)."""
    return {
        "celery": (
            env("CELERY_RABBITMQ_USUARIO", default="gastos-celery"),
            env("CELERY_RABBITMQ_CONTRASENA", default=""),
        ),
        "comandos": (
            env("RABBITMQ_COMANDOS_USUARIO", default="gastos-comandos"),
            env("RABBITMQ_COMANDOS_CONTRASENA", default=""),
        ),
        "respuestas": (
            env("RABBITMQ_RESPUESTAS_USUARIO", default="gastos-respuestas"),
            env("RABBITMQ_RESPUESTAS_CONTRASENA", default=""),
        ),
    }


def leer_rabbitmq_de_desarrollo(*archivos: str) -> None:
    """Las credenciales de desarrollo (uv run infra/rabbitmq/definiciones.py desarrollo), fuera del repositorio. Lo que
    ya esté en el entorno (o en .env) manda."""
    for archivo in archivos:
        ruta = BASE_DIR.parent / "infra" / "local" / "rabbitmq" / archivo
        if ruta.is_file():
            environ.Env.read_env(ruta)


def broker_de_celery(usuario: str, contrasena: str) -> str:
    """La URL del broker de Celery: amqps:// a su vhost ("/", el de Celery: ahí no hay nada más). Sin contraseña, la
    URL no lleva ninguna y el broker la rechaza (los tests no la usan: CELERY_TASK_ALWAYS_EAGER)."""
    return url_amqp(usuario, contrasena, RABBITMQ_HOST, RABBITMQ_PUERTO, "/")


RABBITMQ = credenciales_rabbitmq()
CELERY_BROKER_URL = broker_de_celery(*RABBITMQ["celery"])
CELERY_BROKER_USE_SSL = opciones_tls(RABBITMQ_CA, RABBITMQ_HOST)
# Celery publica las tareas en el exchange por defecto ("", amq.default) con la cola como routing key: desde él se llega
# a CUALQUIER cola del vhost. Por eso Celery tiene su vhost ("/") y su usuario solo tiene permisos ahí: en ese vhost
# no hay nada más que sus colas. Sus permisos, en infra/rabbitmq/definitions.json

# ¿Fallar si un evento se guarda fuera de transaction.atomic()? En dev y tests sí (dev.py, test.py);
# en producción se registra el error y se sigue: perder el evento es malo, tirar la petición, peor.
EVENTOS_EXIGIR_TRANSACCION = False

# ¿Fallar si se escribe con el ORM algo cuyos eventos solo publica un use case? En dev, tests y E2E sí; en producción
# se registra el error y se sigue (core/infrastructure/signals/red_de_seguridad.py, módulo 88).
EXIGIR_CASOS_DE_USO = False
