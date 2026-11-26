# oauth/application/cambiar_intercambios_de_cliente_use_case/dtos/cambiar_intercambios_de_cliente_input_dto.py
# (módulo 123)
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CambiarIntercambiosDeClienteInputDTO:
    client_id: str
    poner: Mapping[str, frozenset[str]] = field(default_factory=dict)  # audiencia → scopes (sustituye los que tenga)
    quitar: tuple[str, ...] = ()  # audiencias que ya no
