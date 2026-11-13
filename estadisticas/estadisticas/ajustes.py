# estadisticas/ajustes.py — configuración por variables de entorno (o un .env junto a pyproject.toml), con
# pydantic-settings (módulo 85). Solo la leen el composition root y la infraestructura (módulo 89).
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Su PROPIA base de datos: el servicio nunca lee la de Django (módulo 85, §2)
    database_url: str = "postgresql+psycopg://gastos:gastos@localhost:5432/estadisticas"
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_grupo: str = "estadisticas"  # el consumer group: Kafka guarda por él hasta dónde ha leído
    topic_movimientos: str = "gastos.movimientos"
    topic_membresias: str = "gastos.membresias"
    topic_sesiones: str = "gastos.sesiones"  # módulo 92: las sesiones cerradas
    topic_dlq: str = "estadisticas.aparcados"  # ejercicio 3: mensajes que no se pueden aplicar
    # Módulo 90: las claves públicas de Django, de su JWKS (con caché; un kid nuevo hace que se pidan otra vez)
    jwt_jwks_url: str = "http://localhost:8000/api/v1/auth/jwks/"
    jwt_issuer: str = "gastos"  # el ISSUER de SIMPLE_JWT


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
