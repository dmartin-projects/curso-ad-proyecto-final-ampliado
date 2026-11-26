# core/domain/enums/tipo_de_token.py — los tipos de token del token exchange (RFC 8693 §3) que usa Gastos (módulo 123)
from enum import StrEnum


class TipoDeToken(StrEnum):
    """Lo que dice `subject_token_type` (y `issued_token_type` en la respuesta). Son URIs del registro de la IANA."""

    JWT = "urn:ietf:params:oauth:token-type:jwt"  # el access token de la SPA (simplejwt): un JWT sin más
    ACCESS_TOKEN = "urn:ietf:params:oauth:token-type:access_token"  # un access token del authorization server (gst_at_)
