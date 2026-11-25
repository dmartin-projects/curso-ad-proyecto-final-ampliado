# core/tests/fakes/tokens_de_servicio_fake.py — ITokenDeServicio en memoria (módulo 119)
from core.application.ports.i_token_de_servicio import ITokenDeServicio
from core.domain.exceptions.token_de_servicio_no_disponible_exception import TokenDeServicioNoDisponibleException


class TokensDeServicioFake(ITokenDeServicio):
    """token-1, token-2…: uno nuevo tras cada descartar. Con `caido`, como si el authorization server no contestara."""

    def __init__(self):
        self.n, self.pedidos, self.descartados, self.caido = 1, [], [], False

    def token(self, audiencia, scopes):
        if self.caido:
            raise TokenDeServicioNoDisponibleException("de prueba")
        self.pedidos.append((audiencia, frozenset(scopes)))
        return f"token-{self.n}"

    def descartar(self, audiencia, scopes, token):
        self.descartados.append(token)
        if token == f"token-{self.n}":
            self.n += 1
