"""DesatascarTicketUseCase con los fakes (módulos 79 y 88): soporte vuelve a encolar un ticket parado."""

from datetime import timedelta

import pytest

from core.domain.enums.accion import Accion
from core.domain.enums.rol import Rol
from core.domain.exceptions.sin_permiso_exception import SinPermisoException
from tickets.application.desatascar_ticket_use_case.dtos.desatascar_ticket_input_dto import DesatascarTicketInputDTO
from tickets.domain.enums.estado_ticket import EstadoTicket
from tickets.domain.events.ticket_pendiente_event import TicketPendienteEvent
from tickets.domain.exceptions.estado_no_permitido_exception import EstadoNoPermitidoException
from tickets.tests.fakes.mundo import AHORA, Mundo, actor

E = EstadoTicket
SOPORTE = actor(Rol.ADMIN, usuario_id=99)


def quieto(mundo, ticket, minutos):
    mundo.tickets.actualizado[ticket.id] = AHORA - timedelta(minutes=minutos)


def test_el_atascado_vuelve_a_la_cola_con_los_intentos_a_cero_y_auditado():
    mundo = Mundo()
    atascado = mundo.ticket(E.PROCESANDO, intentos=8)  # el barrido lo habría dado por venenoso
    quieto(mundo, atascado, 45)

    mundo.desatascar.ejecutar(DesatascarTicketInputDTO(atascado.hogar_id, SOPORTE, atascado.id))

    assert mundo.tickets.obtener(atascado.hogar_id, atascado.id).intentos == 0
    assert mundo.eventos.publicados == [TicketPendienteEvent(atascado.id)]
    [(accion, _, pk, usuario, cambios)] = mundo.auditoria.registros
    assert (accion, pk, usuario, cambios["intentos"]) == (Accion.MODIFICAR, atascado.id, 99, ["8", "0"])


@pytest.mark.parametrize(("estado", "minutos"), [(E.PROCESANDO, 5), (E.REVISAR, 600)])
def test_uno_vivo_o_terminado_no_se_toca(estado, minutos):
    mundo = Mundo()
    t = mundo.ticket(estado)
    quieto(mundo, t, minutos)
    with pytest.raises(EstadoNoPermitidoException):
        mundo.desatascar.ejecutar(DesatascarTicketInputDTO(t.hogar_id, SOPORTE, t.id))
    assert mundo.eventos.publicados == [] and mundo.auditoria.registros == []


def test_un_miembro_no_puede():
    mundo = Mundo()
    t = mundo.ticket(E.PENDIENTE)
    with pytest.raises(SinPermisoException):
        mundo.desatascar.ejecutar(DesatascarTicketInputDTO(t.hogar_id, actor(Rol.MIEMBRO), t.id))
