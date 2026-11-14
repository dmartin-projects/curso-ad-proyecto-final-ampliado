# tickets/application/desatascar_ticket_use_case/dtos/desatascar_ticket_input_dto.py (módulos 79 y 88)
from dataclasses import dataclass

from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class DesatascarTicketInputDTO:
    hogar_id: int
    actor: Actor
    ticket_id: int
