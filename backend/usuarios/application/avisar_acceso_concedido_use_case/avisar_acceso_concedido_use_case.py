# usuarios/application/avisar_acceso_concedido_use_case/avisar_acceso_concedido_use_case.py — un email al dar acceso a una aplicación (módulo 92)
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from usuarios.application.avisar_acceso_concedido_use_case.dtos.avisar_acceso_concedido_input_dto import (
    AvisarAccesoConcedidoInputDTO,
)
from usuarios.application.avisar_acceso_concedido_use_case.i_avisar_acceso_concedido_use_case import (
    IAvisarAccesoConcedidoUseCase,
)
from usuarios.domain.events.seguridad_cambiada_event import SeguridadCambiadaEvent


class AvisarAccesoConcedidoUseCase(IAvisarAccesoConcedidoUseCase):
    """La cuenta ha dado acceso a una aplicación (el authorization server, módulo 90). Es un acceso que dura y que no
    pasa por un step-up (§6.1): quien encuentre la sesión abierta podría conectar gastos-cli. Lo decide el
    authorization server; las cuentas solo avisan, con el mismo email que los demás cambios de seguridad."""

    def __init__(self, *, eventos: IPublicadorEventos):
        self.eventos = eventos

    def ejecutar(self, entrada: AvisarAccesoConcedidoInputDTO) -> None:
        self.eventos.publicar(SeguridadCambiadaEvent(entrada.usuario_id, "aplicacion_conectada", entrada.aplicacion))
