# core/infrastructure/identidad/auth_delegada.py — el token EN NOMBRE de una persona en cada petición de httpx
# (módulo 123)
#
# Como AuthDeServicio, pero el token sale de un token exchange con el de la persona (ITokenDelegado): sub = la
# persona, act = gastos-backend. Sin el reintento del 401: el token es nuevo en cada petición (no hay caché que
# limpiar), y uno que el servicio rechaza nada más emitirse es de una persona cuya sesión acaba de cerrarse o que ya
# no puede: pedir otro con el mismo token de partida daría lo mismo.
import httpx

from core.application.ports.i_token_delegado import ITokenDelegado
from core.domain.vo.credencial_de_persona import CredencialDePersona


class AuthDelegada(httpx.Auth):
    def __init__(self, tokens: ITokenDelegado, persona: CredencialDePersona, audiencia: str, scopes: frozenset[str]):
        self.tokens, self.persona, self.audiencia, self.scopes = tokens, persona, audiencia, frozenset(scopes)

    def auth_flow(self, request: httpx.Request):
        token = self.tokens.en_nombre_de(self.persona, self.audiencia, self.scopes)
        request.headers["Authorization"] = f"Bearer {token}"
        yield request
