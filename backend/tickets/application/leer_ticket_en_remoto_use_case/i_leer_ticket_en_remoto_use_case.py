# tickets/application/leer_ticket_en_remoto_use_case/i_leer_ticket_en_remoto_use_case.py (módulo 86b)
from abc import ABC, abstractmethod

from tickets.application.leer_ticket_en_remoto_use_case.dtos.leer_ticket_en_remoto_input_dto import (
    LeerTicketEnRemotoInputDTO,
)


class ILeerTicketEnRemotoUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: LeerTicketEnRemotoInputDTO) -> str: ...
