# tickets/application/reclamar_para_leer_use_case/i_reclamar_para_leer_use_case.py (módulo 86b)
from abc import ABC, abstractmethod

from tickets.application.reclamar_para_leer_use_case.dtos.reclamar_para_leer_input_dto import ReclamarParaLeerInputDTO
from tickets.domain.read_models.ticket_para_leer import TicketParaLeer


class IReclamarParaLeerUseCase(ABC):
    @abstractmethod
    def ejecutar(self, entrada: ReclamarParaLeerInputDTO) -> TicketParaLeer | None: ...
