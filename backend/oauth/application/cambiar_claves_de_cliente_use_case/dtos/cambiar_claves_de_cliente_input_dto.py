# oauth/application/cambiar_claves_de_cliente_use_case/dtos/cambiar_claves_de_cliente_input_dto.py (ejercicio 2 del
# módulo 119)
from dataclasses import dataclass


@dataclass(frozen=True)
class CambiarClavesDeClienteInputDTO:
    client_id: str
    anadir: dict | None = None  # un JWKS con las claves nuevas (públicas)
    retirar: str | None = None  # el kid de la que ya no se usa
