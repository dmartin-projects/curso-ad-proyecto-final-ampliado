# usuarios/application/cambiar_contrasena_use_case/cambiar_contrasena_use_case.py (módulos 35 y 88)
from core.application.ports.i_publicador_eventos import IPublicadorEventos
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from usuarios.application.cambiar_contrasena_use_case.dtos.cambiar_contrasena_input_dto import CambiarContrasenaInputDTO
from usuarios.application.cambiar_contrasena_use_case.i_cambiar_contrasena_use_case import ICambiarContrasenaUseCase
from usuarios.application.ports.i_politica_de_contrasenas import IPoliticaDeContrasenas
from usuarios.application.ports.i_sesiones import ISesiones
from usuarios.application.ports.i_tokens import ITokens
from usuarios.application.shared.contrasenas import exigir_politica
from usuarios.domain.events.seguridad_cambiada_event import SeguridadCambiadaEvent
from usuarios.domain.exceptions.contrasena_actual_incorrecta_exception import ContrasenaActualIncorrectaException
from usuarios.domain.repositories.i_cuenta_command_repository import ICuentaCommandRepository
from usuarios.domain.vo.par_de_tokens import ParDeTokens


class CambiarContrasenaUseCase(ICambiarContrasenaUseCase):
    def __init__(
        self,
        *,
        cuentas: ICuentaCommandRepository,
        politica: IPoliticaDeContrasenas,
        sesiones: ISesiones,
        tokens: ITokens,
        eventos: IPublicadorEventos,
        uow: IUnidadDeTrabajo,
    ):
        self.cuentas, self.politica, self.sesiones, self.uow = cuentas, politica, sesiones, uow
        self.tokens, self.eventos = tokens, eventos

    def ejecutar(self, entrada: CambiarContrasenaInputDTO) -> ParDeTokens | None:
        if not self.cuentas.comprobar_contrasena(entrada.usuario_id, entrada.actual):
            raise ContrasenaActualIncorrectaException()
        exigir_politica(self.politica, entrada.nueva, "nueva", usuario_id=entrada.usuario_id)
        with self.uow:
            self.cuentas.cambiar_contrasena(entrada.usuario_id, entrada.nueva)
            self.eventos.publicar(SeguridadCambiadaEvent(entrada.usuario_id, "contrasena_cambiada"))
            if not entrada.sid:
                self.sesiones.cerrar_todas(entrada.usuario_id)
                return None
            self.sesiones.cerrar_las_demas(entrada.usuario_id, entrada.sid)  # las demás vuelven a entrar
            # esta sigue: CHECK_REVOKE_TOKEN deja sin valor sus tokens de antes, así que recibe otros
            tokens = self.tokens.emitir(entrada.usuario_id, entrada.sid)
            self.sesiones.refresh_emitido(entrada.sid, tokens.jti)
        return tokens
