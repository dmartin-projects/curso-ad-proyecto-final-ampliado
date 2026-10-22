# usuarios/infrastructure/api/v1/views/tokens_nuevos.py — un par nuevo para quien acaba de cambiar o poner su
# contraseña (módulos 35 y 88)
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from usuarios.infrastructure.api.v1.views.cookie_refresh import poner_cookie_refresh


def con_tokens_nuevos(usuario) -> Response:
    """CHECK_REVOKE_TOKEN deja sin valor los access de antes, también el de esta pestaña: se le da un par nuevo (el
    access en la respuesta, el refresh en su cookie) y quien cambia la contraseña sigue dentro."""
    usuario.refresh_from_db(fields=["password"])  # el use case la cambió en la BD; el token lleva su hash
    refresh = RefreshToken.for_user(usuario)
    respuesta = Response({"access": str(refresh.access_token)})
    poner_cookie_refresh(respuesta, str(refresh))
    return respuesta
