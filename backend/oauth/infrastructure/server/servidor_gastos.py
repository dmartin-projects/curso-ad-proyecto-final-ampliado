# oauth/infrastructure/server/servidor_gastos.py — el servidor de oauthlib con lo que Gastos cambia (módulo 119)
#
# OAUTH2_SERVER_CLASS: el de OpenID Connect de oauthlib (el que DOT usa con OIDC_ENABLED), con una vida distinta para
# los tokens de servicio. oauthlib la pide ANTES de generar el token (BearerToken.create_token: `expires_in` →
# `token_generator`), así que el JWT y la fila de AccessToken caducan a la vez.
from django.conf import settings
from oauthlib.openid import Server


class ServidorGastos(Server):
    def __init__(self, request_validator, token_expires_in=None, *args, **kwargs):
        def vida(request) -> int:
            # Los de servicio (un JWT que nadie puede revocar: el resource server no pregunta), 5 minutos; los opacos,
            # los de siempre (ACCESS_TOKEN_EXPIRE_SECONDS)
            if getattr(request, "audiencia_de_servicio", None):
                return settings.OAUTH_TOKEN_DE_SERVICIO_SEGUNDOS
            return token_expires_in(request) if callable(token_expires_in) else token_expires_in

        super().__init__(request_validator, vida, *args, **kwargs)
