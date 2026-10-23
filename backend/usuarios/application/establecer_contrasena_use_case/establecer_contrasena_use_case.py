# usuarios/application/establecer_contrasena_use_case/establecer_contrasena_use_case.py (módulo 91)
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from usuarios.application.establecer_contrasena_use_case.dtos.establecer_contrasena_input_dto import (
    EstablecerContrasenaInputDTO,
)
from usuarios.application.establecer_contrasena_use_case.i_establecer_contrasena_use_case import (
    IEstablecerContrasenaUseCase,
)
from usuarios.application.ports.i_politica_de_contrasenas import IPoliticaDeContrasenas
from usuarios.application.ports.i_sesiones import ISesiones
from usuarios.application.ports.i_tokens import ITokens
from usuarios.application.shared.contrasenas import exigir_politica
from usuarios.domain.exceptions.ya_tiene_contrasena_exception import YaTieneContrasenaException
from usuarios.domain.repositories.i_cuenta_command_repository import ICuentaCommandRepository
from usuarios.domain.vo.par_de_tokens import ParDeTokens


class EstablecerContrasenaUseCase(IEstablecerContrasenaUseCase):
    """Una cuenta creada con un proveedor no tiene contraseña. Ponerle una es añadir otra forma de entrar (y poder
    quitar después el proveedor). Si ya tiene, se cambia con CambiarContrasenaUseCase, que pide la actual."""

    def __init__(
        self,
        *,
        cuentas: ICuentaCommandRepository,
        politica: IPoliticaDeContrasenas,
        sesiones: ISesiones,
        tokens: ITokens,
        uow: IUnidadDeTrabajo,
    ):
        self.cuentas, self.politica, self.sesiones, self.tokens, self.uow = cuentas, politica, sesiones, tokens, uow

    def ejecutar(self, entrada: EstablecerContrasenaInputDTO) -> ParDeTokens | None:
        if self.cuentas.tiene_contrasena(entrada.usuario_id):
            raise YaTieneContrasenaException()
        exigir_politica(self.politica, entrada.nueva, "nueva", usuario_id=entrada.usuario_id)
        with self.uow:
            self.cuentas.cambiar_contrasena(entrada.usuario_id, entrada.nueva)
            if not entrada.sid:
                return None
            # CHECK_REVOKE_TOKEN deja sin valor los tokens de antes: esta sesión recibe otros y sigue
            tokens = self.tokens.emitir(entrada.usuario_id, entrada.sid)
            self.sesiones.refresh_emitido(entrada.sid, tokens.jti)
        return tokens
