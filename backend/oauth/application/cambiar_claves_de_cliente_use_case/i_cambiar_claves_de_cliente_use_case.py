# oauth/application/cambiar_claves_de_cliente_use_case/i_cambiar_claves_de_cliente_use_case.py (ejercicio 2 del 119)
from abc import ABC, abstractmethod

from oauth.application.cambiar_claves_de_cliente_use_case.dtos.cambiar_claves_de_cliente_input_dto import (
    CambiarClavesDeClienteInputDTO,
)


class ICambiarClavesDeClienteUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: CambiarClavesDeClienteInputDTO) -> list[str]:
        """Los kids que le quedan, en orden."""
