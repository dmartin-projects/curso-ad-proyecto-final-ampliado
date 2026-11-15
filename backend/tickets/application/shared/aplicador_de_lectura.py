# tickets/application/shared/aplicador_de_lectura.py — el último paso del pipeline, el que escribe (módulos 74, 88 y 86b)
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from core.domain.vo.actor import Actor
from tickets.application.ports.i_gastos import IGastos
from tickets.domain.enums.estado_ticket import EstadoTicket
from tickets.domain.events.ticket_terminado_event import TicketTerminadoEvent
from tickets.domain.repositories.i_ticket_command_repository import ITicketCommandRepository
from tickets.domain.services.motivos_de_revision import motivos_de_revision
from tickets.domain.vo.datos_ticket import DatosTicket


class AplicadorDeLectura:
    """Lo leído (o que no se pudo leer) se convierte en el estado del ticket y, si hay total, en su gasto.

    Lo comparten el pipeline de Celery (ProcesarTicketUseCase, todo en el worker) y la Lambda (EntregarLecturaUseCase,
    que recibe lo que ella leyó): las dos lecturas terminan igual. Con el ticket bloqueado y solo si sigue en
    `procesando`: una entrega duplicada (Celery con acks_late, SQS "al menos una vez") no crea otro gasto."""

    def __init__(
        self,
        *,
        tickets: ITicketCommandRepository,
        gastos: IGastos,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
        reloj: IReloj,
        umbral_confianza: float,
    ):
        self.tickets, self.gastos, self.eventos = tickets, gastos, eventos
        self.uow, self.reloj, self.umbral = uow, reloj, umbral_confianza

    def sin_datos(self, ticket_id: int, estado: EstadoTicket, mensaje: str) -> EstadoTicket | None:
        """`revisar` (la IA no sacó nada útil: lo completará la persona) o `error` (reprocesable)."""
        with self.uow:
            if not self.tickets.terminar_sin_gasto(ticket_id, estado, mensaje[:1000], self.reloj.ahora()):
                return None  # ya estaba terminado
            self.eventos.publicar(TicketTerminadoEvent(ticket_id))
        return estado

    def con_datos(self, ticket_id: int, datos: DatosTicket) -> EstadoTicket:
        with self.uow:
            ticket = self.tickets.bloquear(ticket_id)
            if ticket.estado != EstadoTicket.PROCESANDO:
                return ticket.estado  # otro worker (u otra entrega) ya lo terminó
            motivos = motivos_de_revision(datos, hoy=self.reloj.hoy(), umbral=self.umbral)
            gasto = None
            if datos.total is not None:  # sin total no hay gasto: lo completará la persona al confirmar
                gasto = self.gastos.apuntar(
                    hogar_id=ticket.hogar_id,
                    actor=Actor.sistema(en_nombre_de=ticket.subido_por_id),  # el gasto, a nombre de quien lo subió
                    cuenta_id=ticket.cuenta_id,
                    fecha=datos.fecha or self.reloj.hoy(),
                    total=datos.total,
                    concepto=datos.comercio or "Ticket",
                    comercio=datos.comercio,
                    nif=datos.nif,
                    categoria_sugerida=datos.categoria,
                    revisado=not motivos,
                )
            ticket.aplicar(datos, motivos, gasto, self.reloj.ahora())
            self.tickets.guardar(ticket)
            self.eventos.publicar(TicketTerminadoEvent(ticket.id))
        return ticket.estado
