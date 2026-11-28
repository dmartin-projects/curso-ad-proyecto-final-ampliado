from cryptography.fernet import Fernet

from core.infrastructure.security.claves_jwt import nueva_clave_privada, publica_de
from core.tests import pki
from oauth.infrastructure.crypto.claves import nueva_clave_pem

from .base import *  # noqa: F403

ALLOWED_HOSTS = ["testserver", "localhost"]  # el validador de origen del WebSocket lo lee al importar asgi.py
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
TASKS = {"default": {"BACKEND": "django.tasks.backends.immediate.ImmediateBackend", "QUEUES": ["default", "emails"]}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}

EVENTOS_EXIGIR_TRANSACCION = True  # módulo 85: un evento fuera de atomic() rompe el test
EXIGIR_CASOS_DE_USO = True  # módulo 88: una escritura sin use case (sin sus eventos) rompe el test
# Módulo 90: una clave de firma nueva en cada ejecución (cada worker de xdist, la suya); nada que configurar
OAUTH2_PROVIDER["OIDC_RSA_PRIVATE_KEY"] = nueva_clave_pem()
# Módulo 94: los cassettes del agente se grabaron sin tope de salida por vuelta, y el body de la petición tiene que
# coincidir byte a byte. Al volver a grabarlos con Groq, esta línea sobra: test_cada_vuelta_lleva_su_tope_de_salida
# ya comprueba con el fake que el tope viaja
ASISTENTE_TOKENS_POR_VUELTA = None
# Módulo 92: una clave nueva para cifrar los secretos TOTP; las de los tests nunca han cifrado nada fuera de ellos
MFA_CLAVES = [Fernet.generate_key().decode()]

# Módulo 100: sin modelo de embeddings en los tests (no se descarga nada): los que lo necesitan usan un fake
ASISTENTE_EMBEDDINGS = ""
# Módulo 102: sin clasificador de inyecciones (sería una llamada a Groq por cada ticket): los tests usan un fake
ASISTENTE_DETECTOR_INYECCION = ""
# Módulo 104: el servidor MCP, en el host del cliente de pruebas (httpx con un ASGITransport)
ASISTENTE_MCP_URL = "http://testserver/api/mcp"
# Módulo 101: el rol del text-to-SQL (la contraseña la pone un fixture de sesión con ALTER ROLE)
ASISTENTE_SQL_PASSWORD = "gastos-asistente-sql-test"
# Módulo 118: el PDF, en el proceso, aunque tu .env diga INFORMES_MAQUETADOR=grpc (base.py lo lee): los tests no
# dependen de tu .env. Los del maquetador lo cambian con el fixture settings
INFORMES_MAQUETADOR = "local"

# Módulo 119: la clave de gastos-backend, nueva en cada ejecución (la pública se registra en cada test que la usa:
# oauth/tests/infrastructure/servicio.py), y su token endpoint en el host del cliente de pruebas
CLIENTE_DE_SERVICIO["clave"] = nueva_clave_pem()
CLIENTE_DE_SERVICIO["token_url"] = "http://testserver/api/oauth/token/"
# Módulo 120: el certificado de cliente de gastos-backend, de una CA nueva en cada ejecución (core/tests/pki.py, con
# infra/ca/crear.py): los tests del maquetador y de estadísticas montan sus servidores con la misma CA
GASTOS_BACKEND_TLS_DIR = str(pki.directorio() / "backend")
# Módulo 121: los tests de Kafka van contra el broker de desarrollo (compose.eventos.yaml; en el CI, el mismo): su CA es
# la de desarrollo y solo se conectan como admin, que crea para cada test sus topics, sus usuarios y sus ACLs. El relay
# no tiene credenciales: cada test le da las de un usuario de usar y tirar (eventos/tests/infrastructure/kafka/)
leer_kafka_de_desarrollo("admin.env")
_, _, KAFKA_ADMIN_USUARIO, KAFKA_ADMIN_CONTRASENA = credenciales_kafka()
KAFKA_USUARIO = KAFKA_CONTRASENA = ""
KAFKA_CA = env("KAFKA_CA", default=str(BASE_DIR.parent / "infra" / "local" / "ca" / "ca" / "ca.crt"))
# Módulo 85: una clave RSA nueva en cada ejecución (cada worker de xdist, la suya); nada que configurar
SIMPLE_JWT["SIGNING_KEY"] = nueva_clave_privada()
SIMPLE_JWT["VERIFYING_KEY"] = publica_de(SIMPLE_JWT["SIGNING_KEY"])
# Módulo 122: los tests de RabbitMQ van contra el broker de desarrollo (compose.yaml; en el CI, el mismo), con su CA y
# los usuarios del catálogo, cada test en su vhost (eventos/tests/infrastructure/rabbitmq/broker.py). Ningún proceso
# tiene credenciales por defecto: cada test da las suyas
RABBITMQ_CA = env("RABBITMQ_CA", default=str(BASE_DIR.parent / "infra" / "local" / "ca" / "ca" / "ca.crt"))
