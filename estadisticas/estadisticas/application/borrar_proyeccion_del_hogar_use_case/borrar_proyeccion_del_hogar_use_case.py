# estadisticas/application/borrar_proyeccion_del_hogar_use_case/borrar_proyeccion_del_hogar_use_case.py — borrar todo
# lo de un hogar (ejercicio 1 del módulo 119)
#
# Una operación de ALTO RIESGO (irreversible, y con datos personales: RGPD). Por eso su endpoint no se fía solo del
# JWT, que se comprueba en local: pregunta además al authorization server si el token sigue vivo (introspección).
import logging

from estadisticas.application.borrar_proyeccion_del_hogar_use_case.dtos.borrar_proyeccion_del_hogar_input_dto import (
    BorrarProyeccionDelHogarInputDTO,
)
from estadisticas.application.borrar_proyeccion_del_hogar_use_case.dtos.proyeccion_borrada_output_dto import (
    ProyeccionBorradaOutputDTO,
)
from estadisticas.application.borrar_proyeccion_del_hogar_use_case.i_borrar_proyeccion_del_hogar_use_case import (
    IBorrarProyeccionDelHogarUseCase,
)
from estadisticas.application.decorators.with_transaction import with_transaction
from estadisticas.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from estadisticas.domain.repositories.i_proyeccion_del_hogar_command_repository import (
    IProyeccionDelHogarCommandRepository,
)

logger = logging.getLogger("estadisticas.auditoria")


class BorrarProyeccionDelHogarUseCase(IBorrarProyeccionDelHogarUseCase):
    def __init__(self, *, uow: IUnidadDeTrabajo, proyeccion: IProyeccionDelHogarCommandRepository):
        self.uow, self.proyeccion = uow, proyeccion

    async def ejecutar(self, entrada: BorrarProyeccionDelHogarInputDTO) -> ProyeccionBorradaOutputDTO:
        movimientos, membresias = await self._borrar(entrada.hogar_id)  # confirmado: el aviso, después
        logger.warning(
            "proyección del hogar %s borrada por %s: %s movimientos, %s membresías",
            entrada.hogar_id,
            entrada.pedido_por,
            movimientos,
            membresias,
        )
        return ProyeccionBorradaOutputDTO(hogar_id=entrada.hogar_id, movimientos=movimientos, membresias=membresias)

    @with_transaction
    async def _borrar(self, hogar_id: int) -> tuple[int, int]:
        return await self.proyeccion.borrar(hogar_id)
