# usuarios/application/cerrar_todas_las_sesiones_use_case/cerrar_todas_las_sesiones_use_case.py — todas las sesiones
# de una cuenta, fuera (módulo 92)
from usuarios.application.cerrar_todas_las_sesiones_use_case.dtos.cerrar_todas_las_sesiones_input_dto import (
    CerrarTodasLasSesionesInputDTO,
)
from usuarios.application.cerrar_todas_las_sesiones_use_case.i_cerrar_todas_las_sesiones_use_case import (
    ICerrarTodasLasSesionesUseCase,
)
from usuarios.application.ports.i_sesiones import ISesiones


class CerrarTodasLasSesionesUseCase(ICerrarTodasLasSesionesUseCase):
    """Lo pide soporte al desactivar una cuenta (el backoffice). Sus access tokens ya los rechaza Django (el usuario
    está inactivo), pero no el servicio de estadísticas ni un WebSocket abierto: cerrar las sesiones se lo cuenta."""

    def __init__(self, *, sesiones: ISesiones):
        self.sesiones = sesiones

    def ejecutar(self, entrada: CerrarTodasLasSesionesInputDTO) -> None:
        self.sesiones.cerrar_todas(entrada.usuario_id)
