# usuarios/infrastructure/api/v1/views/tokens_nuevos.py — el par nuevo de la sesión que acaba de cambiar o poner su
# contraseña (módulos 35, 88 y 92)
from rest_framework.response import Response

from usuarios.domain.vo.par_de_tokens import ParDeTokens
from usuarios.infrastructure.api.v1.views.cookie_refresh import poner_cookie_refresh


def sid_de(request) -> str:
    """La sesión de la petición (el claim sid del access, módulo 92). Sin token (force_authenticate), ninguna."""
    return request.auth.get("sid", "") if request.auth is not None else ""


def con_tokens_nuevos(tokens: ParDeTokens | None) -> Response:
    """CHECK_REVOKE_TOKEN deja sin valor los access de antes, también el de esta pestaña: el use case le da a esta
    sesión un par nuevo (el access en la respuesta, el refresh en su cookie) y quien cambia la contraseña sigue
    dentro. Sin sesión de la SPA, no hay nada que renovar."""
    if tokens is None:
        return Response(status=204)
    respuesta = Response({"access": tokens.access})
    poner_cookie_refresh(respuesta, tokens.refresh)
    return respuesta
