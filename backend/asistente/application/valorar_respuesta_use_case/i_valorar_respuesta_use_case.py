# asistente/application/valorar_respuesta_use_case/i_valorar_respuesta_use_case.py (módulo 103)
from abc import ABC, abstractmethod

from asistente.application.shared.dtos.valoracion_output_dto import ValoracionOutputDTO
from asistente.application.valorar_respuesta_use_case.dtos.valorar_respuesta_input_dto import ValorarRespuestaInputDTO


class IValorarRespuestaUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: ValorarRespuestaInputDTO) -> ValoracionOutputDTO:
        """👍 o 👎 a una respuesta de quien pide (con un comentario, si quiere). Repetirlo la cambia: es idempotente."""
