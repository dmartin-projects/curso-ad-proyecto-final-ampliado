# core/tests/fakes/tokens_de_servicio_fake.py — ITokenDeServicio en memoria (módulo 119)
from core.application.ports.i_token_de_servicio import ITokenDeServicio
from core.domain.exceptions.token_de_servicio_no_disponible_exception import TokenDeServicioNoDisponibleException


class TokensDeServicioFake(ITokenDeServicio):
    """token-1, token-2…: uno nuevo tras cada descartar. Con `caido`, como si el authorization server no contestara.
    `prefijo`: otro nombre para los tokens (dos clientes distintos en un mismo test)."""

    def __init__(self):
        self.n, self.pedidos, self.descartados, self.caido, self.prefijo = 1, [], [], False, "token"

    def token(self, audiencia, scopes):
        if self.caido:
            raise TokenDeServicioNoDisponibleException("de prueba")
        self.pedidos.append((audiencia, frozenset(scopes)))
        return f"{self.prefijo}-{self.n}"

    def descartar(self, audiencia, scopes, token):
        self.descartados.append(token)
        if token == f"{self.prefijo}-{self.n}":
            self.n += 1
