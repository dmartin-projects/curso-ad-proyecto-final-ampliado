"""RescatarTicketsAtascadosUseCase con los fakes (módulos 74 y 88).

Un fallo del broker al encolar (el evento sale en on_commit, después del commit) o un mensaje perdido dejaban el
ticket en pendiente para siempre: volver a subir la foto da "ya se subió" y reprocesar exige revisar o error."""

from datetime import timedelta

from tickets.application.rescatar_tickets_atascados_use_case.dtos.rescatar_tickets_atascados_input_dto import (
    RescatarTicketsAtascadosInputDTO,
)
from tickets.domain.enums.estado_ticket import EstadoTicket
from tickets.domain.events.ticket_pendiente_event import TicketPendienteEvent
from tickets.domain.events.ticket_terminado_event import TicketTerminadoEvent
from tickets.tests.fakes.mundo import AHORA, Mundo

E = EstadoTicket
RESCATAR = RescatarTicketsAtascadosInputDTO()


def quieto(mundo, ticket, minutos):
    mundo.tickets.actualizado[ticket.id] = AHORA - timedelta(minutes=minutos)


def test_se_vuelve_a_encolar_lo_atascado_y_nada_mas():
    mundo = Mundo()
    olvidado = mundo.ticket(E.PENDIENTE)  # el broker no respondió al subirlo
    huerfano = mundo.ticket(E.PROCESANDO, intentos=1)  # el worker murió
    reciente = mundo.ticket(E.PROCESANDO, intentos=2)  # reintentando: vivo
    terminado = mundo.ticket(E.REVISAR)
    for t, minutos in ((olvidado, 90), (huerfano, 90), (reciente, 5), (terminado, 900)):
        quieto(mundo, t, minutos)

    assert mundo.rescatar.ejecutar(RESCATAR) == 2
    assert mundo.eventos.publicados == [TicketPendienteEvent(olvidado.id), TicketPendienteEvent(huerfano.id)]
    assert mundo.rescatar.ejecutar(RESCATAR) == 0  # tocados: el siguiente barrido espera a esa entrega


def test_el_que_tumba_al_worker_una_y_otra_vez_acaba_en_error():
    """Un poison message: cada entrega mata al worker (y con reject_on_worker_lost vuelve a la cola)."""
    mundo = Mundo()
    venenoso = mundo.ticket(E.PROCESANDO, intentos=8)
    quieto(mundo, venenoso, 90)

    mundo.rescatar.ejecutar(RESCATAR)

    assert mundo.tickets.obtener(venenoso.hogar_id, venenoso.id).estado == E.ERROR
    assert mundo.eventos.publicados == [TicketTerminadoEvent(venenoso.id)]
