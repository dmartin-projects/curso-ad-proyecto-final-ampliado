# usuarios/application/cerrar_todas_las_sesiones_use_case/i_cerrar_todas_las_sesiones_use_case.py (módulo 92)
from abc import ABC, abstractmethod

from usuarios.application.cerrar_todas_las_sesiones_use_case.dtos.cerrar_todas_las_sesiones_input_dto import (
    CerrarTodasLasSesionesInputDTO,
)


class ICerrarTodasLasSesionesUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: CerrarTodasLasSesionesInputDTO) -> None: ...
