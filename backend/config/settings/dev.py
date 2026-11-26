from .base import *  # noqa: F403

DEBUG = True
# "dev": el maquetador como contenedor (compose.servicios.yaml) pide el JWKS a dev:8000 por la red interna (módulo 119)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "dev"]
REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] += ["rest_framework.renderers.BrowsableAPIRenderer"]
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {"host": "localhost", "port": 1025},
    }
}
STORAGES["default"] = {
    "BACKEND": "storages.backends.s3.S3Storage",
    "OPTIONS": {
        "bucket_name": env("S3_BUCKET", default="gastos"),
        "endpoint_url": env("S3_ENDPOINT_URL", default="http://localhost:9000"),
        "access_key": env("S3_ACCESS_KEY", default="rustfs"),
        "secret_key": env("S3_SECRET_KEY", default="rustfs12345"),
        "region_name": "us-east-1",
        "signature_version": "s3v4",  # firma v4, como en producción (ver módulo 20)
        "querystring_auth": True,
        # Módulo 84: sin hilos. Con ellos (lo normal en boto3), cada subida va en otro hilo, el contexto de
        # OpenTelemetry no lo cruza y el S3.PutObject sale como una traza suelta. Con ficheros de ≤10 MB
        # los hilos (subida en paralelo por partes) no aportan nada.
        "use_threads": False,
    },
}

EVENTOS_EXIGIR_TRANSACCION = True  # módulo 85: un evento fuera de atomic() falla en desarrollo
# Módulo 121: el relay y crear_topics, con las credenciales de desarrollo de infra/local/kafka/
leer_kafka_de_desarrollo("relay.env", "admin.env")
KAFKA_USUARIO, KAFKA_CONTRASENA, KAFKA_ADMIN_USUARIO, KAFKA_ADMIN_CONTRASENA = credenciales_kafka()
EXIGIR_CASOS_DE_USO = True  # módulo 88: una escritura sin use case (sin sus eventos) falla en desarrollo
# Módulo 122: Celery, el relay (los encargos al maquetador) y escuchar_respuestas_maquetador, con las credenciales de
# desarrollo de RabbitMQ (infra/local/rabbitmq/)
leer_rabbitmq_de_desarrollo("celery.env", "relay.env", "respuestas.env")
RABBITMQ = credenciales_rabbitmq()
CELERY_BROKER_URL = broker_de_celery(*RABBITMQ["celery"])
