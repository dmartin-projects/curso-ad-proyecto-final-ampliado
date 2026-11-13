# usuarios/application/avisar_acceso_concedido_use_case/i_avisar_acceso_concedido_use_case.py (módulo 92)
from abc import ABC, abstractmethod

from usuarios.application.avisar_acceso_concedido_use_case.dtos.avisar_acceso_concedido_input_dto import (
    AvisarAccesoConcedidoInputDTO,
)


class IAvisarAccesoConcedidoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: AvisarAccesoConcedidoInputDTO) -> None: ...
