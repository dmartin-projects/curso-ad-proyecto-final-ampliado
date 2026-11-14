# tickets/application/rescatar_tickets_atascados_use_case/i_rescatar_tickets_atascados_use_case.py (módulos 74 y 88)
from abc import ABC, abstractmethod

from tickets.application.rescatar_tickets_atascados_use_case.dtos.rescatar_tickets_atascados_input_dto import (
    RescatarTicketsAtascadosInputDTO,
)


class IRescatarTicketsAtascadosUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: RescatarTicketsAtascadosInputDTO) -> int: ...
