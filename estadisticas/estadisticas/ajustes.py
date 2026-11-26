# estadisticas/ajustes.py — configuración por variables de entorno (o un .env junto a pyproject.toml), con
# pydantic-settings (módulo 85). Solo la leen el composition root y la infraestructura (módulo 89).
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    # Módulo 121: antes que .env, las credenciales de Kafka de desarrollo (uv run infra/kafka/aprovisionar.py
    # desarrollo, fuera del repositorio). Manda lo último: .env, y por encima de los dos, el entorno
    model_config = SettingsConfigDict(env_file=("../infra/local/kafka/estadisticas.env", ".env"), extra="ignore")

    # Su PROPIA base de datos: el servicio nunca lee la de Django (módulo 85, §1)
    database_url: str = "postgresql+psycopg://gastos:gastos@localhost:5432/estadisticas"
    # Módulo 86: Aurora no tiene contraseñas. Con db_iam, DATABASE_URL va sin ella y cada conexión lleva un token de
    # IAM firmado con el rol de la EC2 (y TLS verificado)
    db_iam: bool = False
    aws_region: str = "eu-west-1"
    kafka_bootstrap_servers: str = "localhost:9092"
    # Módulo 121: SASL_SSL con SCRAM-SHA-512 y SU usuario, `estadisticas`: leer los eventos, su grupo y su DLQ (las ACLs
    # de infra/kafka/aprovisionar.py). Sin valores por defecto: sin ellos no arrancan el consumidor ni los comandos
    # (infrastructure/kafka/conexion.py). Y la CA interna (módulo 120), para comprobar el certificado del
    # broker: en desarrollo, ../infra/local/ca/estadisticas/ca.crt (.env.example); en producción, /run/kafka/ca.crt
    kafka_usuario: str = ""
    kafka_contrasena: SecretStr = SecretStr("")
    kafka_ca: Path | None = None
    kafka_grupo: str = "estadisticas"  # el consumer group: Kafka guarda por él hasta dónde ha leído
    topic_movimientos: str = "gastos.movimientos"
    topic_membresias: str = "gastos.membresias"
    topic_sesiones: str = "gastos.sesiones"  # módulo 92: las sesiones cerradas
    topic_dlq: str = "estadisticas.aparcados"  # ejercicio 3: mensajes que no se pueden aplicar
    # Módulo 90: las claves públicas de Django, de su JWKS (con caché; un kid nuevo hace que se pidan otra vez)
    jwt_jwks_url: str = "http://localhost:8000/api/v1/auth/jwks/"
    jwt_issuer: str = "gastos"  # el ISSUER de SIMPLE_JWT
    # Módulo 119: los endpoints internos (/v1/interno/), para otros servicios. Sus tokens son JWT de servicio (RFC
    # 9068) del authorization server de Django: otro emisor y otras claves que los de la SPA
    oauth_emisor: str = "http://localhost:8000/api/oauth"  # el `iss` exacto: OAUTH_ISSUER de Django
    oauth_jwks_url: str = "http://localhost:8000/api/oauth/.well-known/jwks.json"
    oauth_audiencia: str = "https://estadisticas.gastos.internal"  # el `resource` que pide Django: el `aud`
    # Módulo 120: los endpoints internos se sirven SOLO en su listener, con mTLS (python -m estadisticas.interno): ni
    # siquiera existen en la API pública (la de Caddy). Su certificado de servidor y las CA de confianza, en un
    # directorio con ca.crt, tls.crt y tls.key (infra/ca/crear.py); sin él, el listener no arranca
    interno_host: str = "127.0.0.1"
    interno_puerto: int = 8443
    interno_tls_dir: Path | None = None  # desarrollo: ../infra/local/ca/estadisticas; en la imagen, /run/tls
    # Quién puede conectar (el SAN de su certificado de cliente), además de su token
    interno_clientes: frozenset[str] = frozenset({"gastos-backend"})
    # Módulo 123: qué servicios pueden leer el resumen del informe EN NOMBRE de una persona (el `act` de fuera de un
    # token exchange). El authorization server ya decide quién puede pedir esos tokens; esto es la otra mitad
    delegacion_actores: frozenset[str] = frozenset({"gastos-backend"})
    # Ejercicio 1 del 119: la introspección (RFC 7662) de las operaciones de alto riesgo. Sin URL, esas operaciones
    # no se hacen (503). Estadísticas pregunta como cliente `estadisticas` (scope introspection) con su secreto
    oauth_introspeccion_url: str = ""  # http://web:8000/api/oauth/introspect/
    oauth_client_id: str = "estadisticas"
    oauth_client_secret: SecretStr = SecretStr("")
    # "Hoy" (el mes en curso, hasta qué día cuenta): en la zona del proyecto, como TIME_ZONE de Django. El contenedor
    # va en UTC: con date.today(), entre las 00:00 y las 02:00 de Madrid "hoy" sería ayer, y el día 1, el mes anterior
    zona_horaria: str = "Europe/Madrid"
    # La documentación (/estadisticas/docs) y el esquema OpenAPI: en desarrollo sí; en producción, no se publican
    # (caen dentro del handle /estadisticas/* de Caddy). compose.prod.yaml: PUBLICAR_DOCS=false
    publicar_docs: bool = True


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
