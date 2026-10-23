# usuarios/application/establecer_contrasena_use_case/i_establecer_contrasena_use_case.py (módulo 91)
from abc import ABC, abstractmethod

from usuarios.application.establecer_contrasena_use_case.dtos.establecer_contrasena_input_dto import (
    EstablecerContrasenaInputDTO,
)
from usuarios.domain.vo.par_de_tokens import ParDeTokens


class IEstablecerContrasenaUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: EstablecerContrasenaInputDTO) -> ParDeTokens | None: ...
