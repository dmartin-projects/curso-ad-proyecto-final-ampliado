# oauth/application/cambiar_intercambios_de_cliente_use_case/i_cambiar_intercambios_de_cliente_use_case.py (módulo 123)
from abc import ABC, abstractmethod

from oauth.application.cambiar_intercambios_de_cliente_use_case.dtos.cambiar_intercambios_de_cliente_input_dto import (
    CambiarIntercambiosDeClienteInputDTO,
)


class ICambiarIntercambiosDeClienteUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: CambiarIntercambiosDeClienteInputDTO) -> dict[str, frozenset[str]]:
        """La política que le queda."""
