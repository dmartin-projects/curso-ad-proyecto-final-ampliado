# tickets/application/rescatar_tickets_atascados_use_case/rescatar_tickets_atascados_use_case.py (módulos 74 y 88)
from datetime import timedelta

from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from tickets.application.rescatar_tickets_atascados_use_case.dtos.rescatar_tickets_atascados_input_dto import (
    RescatarTicketsAtascadosInputDTO,
)
from tickets.application.rescatar_tickets_atascados_use_case.i_rescatar_tickets_atascados_use_case import (
    IRescatarTicketsAtascadosUseCase,
)
from tickets.domain.enums.estado_ticket import EstadoTicket
from tickets.domain.events.ticket_pendiente_event import TicketPendienteEvent
from tickets.domain.events.ticket_terminado_event import TicketTerminadoEvent
from tickets.domain.repositories.i_ticket_command_repository import ITicketCommandRepository

QUIETO = timedelta(hours=1)  # con los reintentos, entre dos reclamos de uno vivo pasan 15 min como máximo
MAX_INTENTOS = 8
MENSAJE = "No se ha podido procesar el ticket. Puedes volver a intentarlo."


class RescatarTicketsAtascadosUseCase(IRescatarTicketsAtascadosUseCase):
    """Los tickets en pendiente o procesando que nadie procesa. Pasa si el broker no responde al encolar (el evento se
    publica en on_commit, DESPUÉS del commit: la persona ve un 500, el ticket queda en pendiente y volver a subirlo da
    "ya se subió") o si se pierde el mensaje. Se vuelven a encolar, y es seguro: reclamar es idempotente. Con
    MAX_INTENTOS entregas, algo en él tumba al worker (un poison message): a error, para que no dé vueltas. Lo pide
    beat, sin persona: no exige rol."""

    def __init__(
        self, *, tickets: ITicketCommandRepository, eventos: IPublicadorEventos, uow: IUnidadDeTrabajo, reloj: IReloj
    ):
        self.tickets, self.eventos, self.uow, self.reloj = tickets, eventos, uow, reloj

    def ejecutar(self, entrada: RescatarTicketsAtascadosInputDTO) -> int:
        ahora = self.reloj.ahora()
        with self.uow:
            atascados = self.tickets.atascados(ahora - QUIETO)
            for ticket_id, intentos in atascados:
                if intentos >= MAX_INTENTOS:
                    if self.tickets.terminar_sin_gasto(ticket_id, EstadoTicket.ERROR, MENSAJE, ahora):
                        self.eventos.publicar(TicketTerminadoEvent(ticket_id))
                else:
                    self.tickets.tocar(ticket_id, ahora)  # que el siguiente barrido espere a esta entrega
                    self.eventos.publicar(TicketPendienteEvent(ticket_id))
        return len(atascados)
