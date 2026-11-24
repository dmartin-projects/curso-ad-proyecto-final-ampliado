# tickets/application/desatascar_ticket_use_case/desatascar_ticket_use_case.py (módulos 79 y 88)
from core.application.ports.i_auditoria import IAuditoria
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.enums.accion import Accion
from core.domain.enums.rol import Rol
from tickets.application.desatascar_ticket_use_case.dtos.desatascar_ticket_input_dto import DesatascarTicketInputDTO
from tickets.application.desatascar_ticket_use_case.i_desatascar_ticket_use_case import IDesatascarTicketUseCase
from tickets.domain.enums.estado_ticket import ATASCADO
from tickets.domain.events.ticket_pendiente_event import TicketPendienteEvent
from tickets.domain.exceptions.estado_no_permitido_exception import EstadoNoPermitidoException
from tickets.domain.repositories.i_ticket_command_repository import ITicketCommandRepository


class DesatascarTicketUseCase(IDesatascarTicketUseCase):
    """Soporte vuelve a encolar un ticket parado en pendiente o procesando, sin esperar al barrido (Beat lo lanza
    cada 15 minutos, pero solo recoge lo que lleva una hora quieto).

    Solo si lleva ATASCADO sin moverse: encolar uno que se está procesando sería trabajo doble. Los intentos vuelven
    a 0 (lo pide una persona, no es otro reintento) y queda en la auditoría.
    """

    rol_minimo = Rol.ADMIN  # lo pide el backoffice, con Actor.soporte

    def __init__(
        self,
        *,
        tickets: ITicketCommandRepository,
        auditoria: IAuditoria,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
    ):
        self.tickets, self.auditoria, self.eventos, self.uow, self.reloj = tickets, auditoria, eventos, uow, reloj

    def ejecutar(self, entrada: DesatascarTicketInputDTO) -> None:
        entrada.actor.exigir(self.rol_minimo)
        ahora = self.reloj.ahora()
        with self.uow:
            ticket = self.tickets.obtener(entrada.hogar_id, entrada.ticket_id, bloquear=True)
            antes = ticket.instantanea()
            if not self.tickets.reanudar(ticket.id, ahora - ATASCADO, ahora):
                raise EstadoNoPermitidoException()  # terminado, o vivo: no se toca
            ticket.intentos = 0
            self.auditoria.registrar(Accion.MODIFICAR, ticket, entrada.actor.usuario_id, antes=antes)
            self.eventos.publicar(TicketPendienteEvent(ticket.id))
