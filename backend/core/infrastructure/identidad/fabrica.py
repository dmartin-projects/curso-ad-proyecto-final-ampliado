# core/infrastructure/identidad/fabrica.py — el ITokenDeServicio de Django, uno por proceso (módulo 119)
#
# Uno por proceso y no uno por adapter: la caché de tokens vive en él, y el maquetador y estadísticas comparten cliente
# (gastos-backend) aunque cada uno tenga su audiencia. Lo piden los containers de las apps que llaman a otro servicio.
import httpx
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from core.application.ports.i_token_de_servicio import ITokenDeServicio
from core.infrastructure.identidad.tokens_de_servicio_oauth import TokensDeServicioOAuth

TRANSPORTE: httpx.BaseTransport | None = None  # los tests: el token endpoint de Django sin red (conftest.py)
_tokens: TokensDeServicioOAuth | None = None
_ajustes: tuple | None = None


def tokens_de_servicio() -> ITokenDeServicio:
    global _tokens, _ajustes
    c = settings.CLIENTE_DE_SERVICIO
    ajustes = (c["client_id"], c["clave"], c["emisor"], c["token_url"], TRANSPORTE)
    if not c["clave"]:
        raise ImproperlyConfigured(
            "GASTOS_BACKEND_CLAVE_OAUTH: la clave privada de gastos-backend (manage.py generar_clave_de_servicio)"
        )
    if _tokens is None or _ajustes != ajustes:  # (los tests cambian los ajustes: con otros, otro cliente)
        _tokens, _ajustes = (
            TokensDeServicioOAuth(
                client_id=c["client_id"],
                clave_privada=c["clave"],
                emisor=c["emisor"],
                token_url=c["token_url"],
                transporte=TRANSPORTE,
            ),
            ajustes,
        )
    return _tokens
