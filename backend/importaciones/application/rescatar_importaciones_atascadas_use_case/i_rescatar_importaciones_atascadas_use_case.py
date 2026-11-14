# importaciones/application/rescatar_importaciones_atascadas_use_case/i_rescatar_importaciones_atascadas_use_case.py (módulos 75 y 88)
from abc import ABC, abstractmethod

from importaciones.application.rescatar_importaciones_atascadas_use_case.dtos.rescatar_importaciones_atascadas_input_dto import (  # noqa: E501
    RescatarImportacionesAtascadasInputDTO,
)


class IRescatarImportacionesAtascadasUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: RescatarImportacionesAtascadasInputDTO) -> int: ...
