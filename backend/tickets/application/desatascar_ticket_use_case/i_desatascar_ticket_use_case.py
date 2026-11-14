# tickets/application/desatascar_ticket_use_case/i_desatascar_ticket_use_case.py (módulos 79 y 88)
from abc import ABC, abstractmethod

from tickets.application.desatascar_ticket_use_case.dtos.desatascar_ticket_input_dto import DesatascarTicketInputDTO


class IDesatascarTicketUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: DesatascarTicketInputDTO) -> None: ...
