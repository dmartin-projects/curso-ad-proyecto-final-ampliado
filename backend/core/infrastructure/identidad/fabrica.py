# core/infrastructure/identidad/fabrica.py — la identidad de gastos-backend, una por proceso (módulos 119, 120 y 123)
#
# Uno por proceso y no uno por adapter: la caché de tokens vive en él, y el maquetador y estadísticas comparten cliente
# (gastos-backend) aunque cada uno tenga su audiencia. Lo mismo su certificado de mTLS (el contexto TLS, ya cargado).
# Lo piden los containers de las apps que llaman a otro servicio.
from pathlib import Path

import httpx
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from core.application.ports.i_token_de_servicio import ITokenDeServicio
from core.application.ports.i_token_delegado import ITokenDelegado
from core.infrastructure.identidad.tls_de_servicio import TlsDeServicio
from core.infrastructure.identidad.tokens_de_servicio_oauth import TokensDeServicioOAuth

TRANSPORTE: httpx.BaseTransport | None = None  # los tests: el token endpoint de Django sin red (conftest.py)
_tokens: TokensDeServicioOAuth | None = None
_ajustes: tuple | None = None
_tls: TlsDeServicio | None = None


def tokens_de_servicio() -> ITokenDeServicio:
    global _tokens, _ajustes
    c = settings.CLIENTE_DE_SERVICIO
    ajustes = (c["client_id"], c["clave"], c["emisor"], c["token_url"], TRANSPORTE)
    if not c["clave"]:
        raise ImproperlyConfigured(
            "GASTOS_BACKEND_CLAVE_OAUTH: la clave privada de gastos-backend (manage.py generar_clave_de_servicio)"
        )
    if _tokens is None or _ajustes != ajustes:  # (los tests cambian los ajustes: con otros, otro cliente)
        # Ejercicio 1 del 120: un token endpoint https:// es el del proxy interno con mTLS (RFC 8705): Django pide sus
        # tokens con su certificado, y el servidor los liga a él
        verify = tls_de_servicio().contexto_ssl if c["token_url"].startswith("https://") else True
        _tokens, _ajustes = (
            TokensDeServicioOAuth(
                client_id=c["client_id"],
                clave_privada=c["clave"],
                emisor=c["emisor"],
                token_url=c["token_url"],
                transporte=TRANSPORTE,
                verify=verify,
            ),
            ajustes,
        )
    return _tokens


def tokens_delegados() -> ITokenDelegado:
    """Módulo 123: el mismo cliente (gastos-backend, su clave, su aserción), para el token exchange. Sin caché: un
    token por petición (tokens_de_servicio_oauth.py, el porqué)."""
    return tokens_de_servicio()


def tls_de_servicio() -> TlsDeServicio:
    """El certificado de cliente de gastos-backend y las CA de confianza (GASTOS_BACKEND_TLS_DIR). Sin ellos,
    ImproperlyConfigured: no hay llamada a otro servicio sin TLS."""
    global _tls
    if not settings.GASTOS_BACKEND_TLS_DIR:
        raise ImproperlyConfigured("GASTOS_BACKEND_TLS_DIR: el directorio con ca.crt, tls.crt y tls.key (módulo 120)")
    directorio = Path(settings.GASTOS_BACKEND_TLS_DIR)
    if _tls is None or _tls.directorio != directorio:
        _tls = TlsDeServicio(directorio)
    return _tls
