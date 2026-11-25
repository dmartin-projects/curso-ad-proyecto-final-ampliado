# core/infrastructure/identidad/auth_de_servicio.py — el token de servicio en cada petición de httpx (módulo 119)
#
# Un httpx.Auth: httpx llama a auth_flow con cada petición, también con las que repite. El adapter que lo usa no ve el
# token: lo pone esto, y si el servicio responde 401 con `invalid_token` (RFC 6750 §3.1: caducado, de una clave que ya
# no publica…), se tira y se repite UNA vez con uno nuevo. Un 403 (insufficient_scope) no se repite: con otro token
# del mismo cliente, el scope sería el mismo.
import httpx

from core.application.ports.i_token_de_servicio import ITokenDeServicio


class AuthDeServicio(httpx.Auth):
    def __init__(self, tokens: ITokenDeServicio, audiencia: str | None, scopes: frozenset[str]):
        self.tokens, self.audiencia, self.scopes = tokens, audiencia, frozenset(scopes)

    def auth_flow(self, request: httpx.Request):
        token = self.tokens.token(self.audiencia, self.scopes)
        request.headers["Authorization"] = f"Bearer {token}"
        respuesta = yield request
        if respuesta.status_code == 401 and "invalid_token" in respuesta.headers.get("WWW-Authenticate", ""):
            self.tokens.descartar(self.audiencia, self.scopes, token)
            request.headers["Authorization"] = f"Bearer {self.tokens.token(self.audiencia, self.scopes)}"
            yield request
