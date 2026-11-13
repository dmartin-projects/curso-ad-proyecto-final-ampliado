"""El aviso de una aplicación conectada (módulo 92)."""

from usuarios.application.avisar_acceso_concedido_use_case.avisar_acceso_concedido_use_case import (
    AvisarAccesoConcedidoUseCase,
)
from usuarios.application.avisar_acceso_concedido_use_case.dtos.avisar_acceso_concedido_input_dto import (
    AvisarAccesoConcedidoInputDTO,
)
from usuarios.domain.events.seguridad_cambiada_event import SeguridadCambiadaEvent
from usuarios.tests.fakes.mundo import Mundo


def test_dar_acceso_a_una_aplicacion_publica_el_aviso():
    mundo = Mundo()
    AvisarAccesoConcedidoUseCase(eventos=mundo.eventos).ejecutar(AvisarAccesoConcedidoInputDTO(1, "gastos-cli"))
    assert mundo.eventos.publicados == [SeguridadCambiadaEvent(1, "aplicacion_conectada", "gastos-cli")]
