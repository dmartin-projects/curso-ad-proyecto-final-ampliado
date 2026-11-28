# oauth/infrastructure/server/servidor_gastos.py — el servidor de oauthlib con lo que Gastos cambia (módulos 119 y 123)
#
# OAUTH2_SERVER_CLASS: el de OpenID Connect de oauthlib (el que DOT usa con OIDC_ENABLED), con una vida distinta para
# los tokens de servicio. oauthlib la pide ANTES de generar el token (BearerToken.create_token: `expires_in` →
# `token_generator`), así que el JWT y la fila de AccessToken caducan a la vez.
# Módulo 123: y un grant más, el token exchange (RFC 8693), que ni oauthlib ni DOT traen.
from django.conf import settings
from oauthlib.openid import Server

from oauth.infrastructure.server.intercambio_de_tokens import GRANT, IntercambioDeTokens


class ServidorGastos(Server):
    def __init__(self, request_validator, token_expires_in=None, *args, **kwargs):
        def vida(request) -> int:
            # Los de servicio (un JWT cuya revocación no ve nadie: el resource server no pregunta), 5 minutos; los opacos,
            # los de siempre (ACCESS_TOKEN_EXPIRE_SECONDS)
            if getattr(request, "audiencia_de_servicio", None):
                return settings.OAUTH_TOKEN_DE_SERVICIO_SEGUNDOS
            return token_expires_in(request) if callable(token_expires_in) else token_expires_in

        super().__init__(request_validator, vida, *args, **kwargs)
        # El token endpoint elige el grant por `grant_type` (TokenEndpoint.grant_types): este se añade a los de serie.
        # Calcula él mismo la vida del token (la del de partida manda), así que no usa la de arriba
        self.grant_types[GRANT] = IntercambioDeTokens(request_validator)
