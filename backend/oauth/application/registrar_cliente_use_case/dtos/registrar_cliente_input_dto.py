# oauth/application/registrar_cliente_use_case/dtos/registrar_cliente_input_dto.py (módulos 90, 119 y 123)
from collections.abc import Mapping
from dataclasses import dataclass, field

from oauth.domain.enums.tipo_cliente import TipoCliente


@dataclass(frozen=True)
class RegistrarClienteInputDTO:
    nombre: str
    tipo: TipoCliente
    scopes: frozenset[str]
    redirect_uris: tuple[str, ...] = field(default=())
    client_id: str | None = None
    audiencias: Mapping[str, frozenset[str]] = field(default_factory=dict)  # módulo 119: resource → scopes
    jwks: dict | None = None  # módulo 119: sus claves públicas (private_key_jwt)
    intercambios: Mapping[str, frozenset[str]] = field(default_factory=dict)  # módulo 123: audiencia → scopes
