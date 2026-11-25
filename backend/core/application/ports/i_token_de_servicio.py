# core/application/ports/i_token_de_servicio.py — el token con el que Django llama a OTRO servicio (módulo 119)
from abc import ABC, abstractmethod


class ITokenDeServicio(ABC):
    """La identidad de Django (el cliente gastos-backend) ante otro servicio: un access token para una audiencia.

    Lo usan los adapters de salida que llaman a otro servicio (el maquetador por gRPC, estadísticas por REST); el resto
    de Django no ve nunca un token. Lanza TokenDeServicioNoDisponibleException si ahora no se puede conseguir y
    TokenDeServicioRechazadoException si el servidor de autorización dice que no (un error de configuración)."""

    @abstractmethod
    def token(self, audiencia: str | None, scopes: frozenset[str]) -> str:
        """Un token vigente para `audiencia` con `scopes`: el que se tiene si aún vale, o uno nuevo. Sin audiencia
        (ejercicio 3 del 119), uno para la API de Django: opaco, como el de cualquier cliente sin audiencias."""

    @abstractmethod
    def descartar(self, audiencia: str | None, scopes: frozenset[str], token: str) -> None:
        """El servicio ha dicho que `token` ya no vale (401 invalid_token): el siguiente token() pide otro."""
