# oauth/infrastructure/api/authentication/credencial_de_persona.py — el token con el que una persona ha llamado a la
# API, para cambiarlo por otro en su nombre (token exchange, módulo 123)
from rest_framework.authentication import get_authorization_header
from rest_framework_simplejwt.tokens import Token

from core.domain.enums.tipo_de_token import TipoDeToken
from core.domain.vo.credencial_de_persona import CredencialDePersona
from oauth.infrastructure.api.authentication.autenticacion_oauth import AutenticacionOAuth


def credencial_de_persona(request) -> CredencialDePersona | None:
    """El Bearer de la petición, con su tipo según quién lo autenticó: el JWT de la SPA (JWTConSesion) o un gst_at_
    (AutenticacionOAuth). None si no hay persona con token: una sesión de Django, o un token de servicio."""
    partes = get_authorization_header(request).split()
    if len(partes) != 2 or partes[0].lower() != b"bearer" or not request.user.is_authenticated:
        return None
    token = partes[1].decode()
    if isinstance(request.successful_authenticator, AutenticacionOAuth):
        return CredencialDePersona(token, TipoDeToken.ACCESS_TOKEN)
    if isinstance(request.auth, Token):
        return CredencialDePersona(token, TipoDeToken.JWT)
    return None
