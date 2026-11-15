# tickets/application/entregar_lectura_use_case/entregar_lectura_use_case.py (módulo 86b)
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_reloj import IReloj
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from tickets.application.entregar_lectura_use_case.dtos.entregar_lectura_input_dto import EntregarLecturaInputDTO
from tickets.application.entregar_lectura_use_case.i_entregar_lectura_use_case import IEntregarLecturaUseCase
from tickets.application.ports.i_gastos import IGastos
from tickets.application.shared.aplicador_de_lectura import AplicadorDeLectura
from tickets.domain.enums.estado_ticket import EstadoTicket
from tickets.domain.repositories.i_ticket_command_repository import ITicketCommandRepository


class EntregarLecturaUseCase(IEntregarLecturaUseCase):
    """La segunda mitad del pipeline cuando lee la Lambda: lo que ella leyó termina igual que en el worker
    (AplicadorDeLectura). Idempotente: SQS entrega "al menos una vez" y una entrega repetida no crea otro gasto.
    Lo pide un proceso firmado, sin persona: no exige rol."""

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
        self.tickets = tickets
        self.aplicador = AplicadorDeLectura(
            tickets=tickets, gastos=gastos, eventos=eventos, uow=uow, reloj=reloj, umbral_confianza=umbral_confianza
        )

    def ejecutar(self, entrada: EntregarLecturaInputDTO) -> EstadoTicket | None:
        """El estado final, o None si ya estaba terminado. Lo de una entrega repetida lo resuelve el aplicador: con
        datos, bloquea el ticket y solo sigue si está en `procesando`; sin datos, solo cambia uno sin terminar."""
        if entrada.texto:
            self.tickets.guardar_texto(entrada.ticket_id, entrada.texto)  # un reprocesado sin OCR lo aprovecha
        if entrada.fallo:
            return self.aplicador.sin_datos(entrada.ticket_id, EstadoTicket.ERROR, entrada.fallo)
        if entrada.ilegible:
            return self.aplicador.sin_datos(entrada.ticket_id, EstadoTicket.REVISAR, entrada.ilegible)
        return self.aplicador.con_datos(entrada.ticket_id, entrada.datos)  # TicketNoEncontradoException si ya no está
