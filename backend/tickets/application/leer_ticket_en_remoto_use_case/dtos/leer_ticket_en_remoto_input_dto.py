# tickets/application/leer_ticket_en_remoto_use_case/dtos/leer_ticket_en_remoto_input_dto.py (módulo 86b)
from dataclasses import dataclass


@dataclass(frozen=True)
class LeerTicketEnRemotoInputDTO:
    ticket_id: int
