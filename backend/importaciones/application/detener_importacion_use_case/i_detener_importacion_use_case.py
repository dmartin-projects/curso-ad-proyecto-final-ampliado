# importaciones/application/detener_importacion_use_case/i_detener_importacion_use_case.py (módulos 79 y 88)
from abc import ABC, abstractmethod

from importaciones.application.detener_importacion_use_case.dtos.detener_importacion_input_dto import (
    DetenerImportacionInputDTO,
)
from importaciones.application.shared.dtos.importacion_output_dto import ImportacionOutputDTO


class IDetenerImportacionUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: DetenerImportacionInputDTO) -> ImportacionOutputDTO: ...
