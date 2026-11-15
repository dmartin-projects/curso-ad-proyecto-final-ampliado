# tickets/application/reclamar_para_leer_use_case/dtos/reclamar_para_leer_input_dto.py (módulo 86b)
from dataclasses import dataclass


@dataclass(frozen=True)
class ReclamarParaLeerInputDTO:
    ticket_id: int
