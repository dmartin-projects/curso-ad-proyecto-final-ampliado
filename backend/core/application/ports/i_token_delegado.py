# core/application/ports/i_token_delegado.py — un token para OTRO servicio en nombre de una persona (módulo 123)
from abc import ABC, abstractmethod

from core.domain.vo.credencial_de_persona import CredencialDePersona


class ITokenDelegado(ABC):
    """Token exchange (RFC 8693): Django (gastos-backend) cambia el token con el que la persona le ha llamado por uno
    para `audiencia`, con `sub` = la persona y `act` = gastos-backend. El servicio de destino decide con la persona
    (es miembro del hogar o no), no con Django.

    Lanza TokenDeServicioNoDisponibleException si ahora no se puede conseguir (red, 5xx) y
    TokenDeServicioRechazadoException si el servidor de autorización dice que no (la sesión se ha cerrado, el token
    ha caducado, la política no lo permite)."""

    @abstractmethod
    def en_nombre_de(self, persona: CredencialDePersona, audiencia: str, scopes: frozenset[str]) -> str:
        """Un token para `audiencia` con `scopes` (iguales o menos que los de la persona)."""
