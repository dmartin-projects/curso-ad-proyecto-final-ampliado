# tickets/application/entregar_lectura_use_case/i_entregar_lectura_use_case.py (módulo 86b)
from abc import ABC, abstractmethod

from tickets.application.entregar_lectura_use_case.dtos.entregar_lectura_input_dto import EntregarLecturaInputDTO
from tickets.domain.enums.estado_ticket import EstadoTicket


class IEntregarLecturaUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: EntregarLecturaInputDTO) -> EstadoTicket | None: ...
