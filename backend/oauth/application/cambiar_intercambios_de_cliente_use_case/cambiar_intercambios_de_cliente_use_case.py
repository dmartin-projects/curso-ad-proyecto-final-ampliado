# oauth/application/cambiar_intercambios_de_cliente_use_case/cambiar_intercambios_de_cliente_use_case.py — la política
# de token exchange de un cliente ya registrado (módulo 123)
#
# Un cliente registrado antes (gastos-backend, desde el 119) no tiene política: no cambia tokens (denegado por
# defecto). Darle una entrada, o quitársela, es una decisión de quien opera el servidor, con las mismas reglas que al
# registrarlo (validar_politica: solo de servicio, audiencias válidas, scopes de la API de una persona).
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from oauth.application.cambiar_intercambios_de_cliente_use_case.dtos.cambiar_intercambios_de_cliente_input_dto import (
    CambiarIntercambiosDeClienteInputDTO,
)
from oauth.application.cambiar_intercambios_de_cliente_use_case.i_cambiar_intercambios_de_cliente_use_case import (
    ICambiarIntercambiosDeClienteUseCase,
)
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.domain.exceptions.scopes_no_validos_exception import ScopesNoValidosException
from oauth.domain.repositories.i_cliente_command_repository import IClienteCommandRepository
from oauth.domain.services.audiencias import canonica
from oauth.domain.services.intercambio import validar_politica


class CambiarIntercambiosDeClienteUseCase(ICambiarIntercambiosDeClienteUseCase):
    def __init__(self, *, clientes: IClienteCommandRepository, uow: IUnidadDeTrabajo):
        self.clientes, self.uow = clientes, uow

    def ejecutar(self, entrada: CambiarIntercambiosDeClienteInputDTO) -> dict[str, frozenset[str]]:
        with self.uow:
            tipo, politica = self.clientes.intercambios(entrada.client_id)
            if not entrada.poner and not entrada.quitar:
                return politica
            if tipo is not TipoCliente.SERVICIO:
                raise ScopesNoValidosException("Solo un cliente de servicio tiene intercambios.")
            nueva = {a: s for a, s in politica.items() if a not in {canonica(q) for q in entrada.quitar}}
            nueva = validar_politica(nueva | validar_politica(entrada.poner))
            self.clientes.guardar_intercambios(entrada.client_id, nueva)
            return nueva
