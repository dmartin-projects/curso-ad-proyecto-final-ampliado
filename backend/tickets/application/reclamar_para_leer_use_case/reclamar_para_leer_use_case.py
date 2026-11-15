# tickets/application/reclamar_para_leer_use_case/reclamar_para_leer_use_case.py (módulo 86b)
from tickets.application.ports.i_gastos import IGastos
from tickets.application.reclamar_para_leer_use_case.dtos.reclamar_para_leer_input_dto import ReclamarParaLeerInputDTO
from tickets.application.reclamar_para_leer_use_case.i_reclamar_para_leer_use_case import IReclamarParaLeerUseCase
from tickets.domain.read_models.ticket_para_leer import TicketParaLeer
from tickets.domain.repositories.i_ticket_command_repository import ITicketCommandRepository


class ReclamarParaLeerUseCase(IReclamarParaLeerUseCase):
    """La primera mitad del pipeline cuando lee la Lambda: el ticket pasa a `procesando` (como en el worker) y se le da
    lo que necesita para leerlo sin tocar la base de datos. Idempotente: el mismo reclamar que usa Celery, que admite
    un ticket ya en `procesando` (un reintento). Lo pide un proceso firmado, sin persona: no exige rol."""

    def __init__(self, *, tickets: ITicketCommandRepository, gastos: IGastos):
        self.tickets, self.gastos = tickets, gastos

    def ejecutar(self, entrada: ReclamarParaLeerInputDTO) -> TicketParaLeer | None:
        ticket = self.tickets.reclamar(entrada.ticket_id)
        if ticket is None:
            return None  # ya terminado, o borrado: nada que hacer
        return TicketParaLeer(
            ticket_id=ticket.id,
            tipo_archivo=ticket.tipo_archivo,
            url_archivo=self.tickets.url_del_archivo(ticket),
            texto=ticket.texto_ocr if ticket.texto_reutilizable else "",
            categorias=tuple(self.gastos.nombres_de_categorias(ticket.hogar_id)),
        )
