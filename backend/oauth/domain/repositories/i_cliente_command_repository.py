# oauth/domain/repositories/i_cliente_command_repository.py — las aplicaciones registradas (módulos 90, 119 y 123)
from abc import ABC, abstractmethod

from oauth.domain.bo.cliente_nuevo import ClienteNuevo
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.domain.vo.credenciales import Credenciales


class IClienteCommandRepository(ABC):
    """Las aplicaciones registradas en el authorization server (en Django: las Application de django-oauth-toolkit)."""

    @abstractmethod
    def existe(self, client_id: str) -> bool: ...

    @abstractmethod
    def crear(self, cliente: ClienteNuevo) -> Credenciales:
        """El client_id (el pedido o uno aleatorio) y, si es confidencial, un secreto nuevo que no se vuelve a ver."""

    # Ejercicio 2 del 119: las claves públicas de un cliente (private_key_jwt), para rotarlas
    @abstractmethod
    def jwks(self, client_id: str) -> dict | None:
        """Su JWKS registrado; None si no tiene claves. ClienteNoEncontradoException si no existe."""

    @abstractmethod
    def guardar_jwks(self, client_id: str, jwks: dict) -> None: ...

    # Módulo 123: la política de token exchange de un cliente
    @abstractmethod
    def intercambios(self, client_id: str) -> tuple[TipoCliente, dict[str, frozenset[str]]]:
        """Su tipo y su política (vacía: ninguna). ClienteNoEncontradoException si no existe."""

    @abstractmethod
    def guardar_intercambios(self, client_id: str, intercambios: dict[str, frozenset[str]]) -> None: ...
