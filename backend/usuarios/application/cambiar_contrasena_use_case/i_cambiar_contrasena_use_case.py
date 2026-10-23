# usuarios/application/cambiar_contrasena_use_case/i_cambiar_contrasena_use_case.py (módulos 35 y 88)
from abc import ABC, abstractmethod

from usuarios.application.cambiar_contrasena_use_case.dtos.cambiar_contrasena_input_dto import CambiarContrasenaInputDTO
from usuarios.domain.vo.par_de_tokens import ParDeTokens


class ICambiarContrasenaUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: CambiarContrasenaInputDTO) -> ParDeTokens | None: ...
