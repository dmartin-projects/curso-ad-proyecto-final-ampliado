# asistente/application/informe_de_valoraciones_use_case/i_informe_de_valoraciones_use_case.py (módulo 103)
from abc import ABC, abstractmethod

from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_input_dto import (
    InformeDeValoracionesInputDTO,
)
from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_output_dto import (
    InformeDeValoracionesOutputDTO,
)


class IInformeDeValoracionesUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: InformeDeValoracionesInputDTO) -> InformeDeValoracionesOutputDTO:
        """Para el personal (no lleva Actor de un hogar): 👍 y 👎 por versión del prompt, y la cola de 👎."""
