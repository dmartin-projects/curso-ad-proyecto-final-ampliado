# informes/application/confirmar_encargos_use_case/confirmar_encargos_use_case.py (módulo 122)
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo
from informes.application.confirmar_encargos_use_case.dtos.confirmar_encargos_input_dto import (
    ConfirmarEncargosInputDTO,
)
from informes.application.confirmar_encargos_use_case.i_confirmar_encargos_use_case import IConfirmarEncargosUseCase
from informes.domain.repositories.i_informe_command_repository import IInformeCommandRepository


class ConfirmarEncargosUseCase(IConfirmarEncargosUseCase):
    """PENDIENTE → ENCARGADO: el relay ya tiene la confirmación del broker. Si se pierde (el relay muere justo antes),
    no pasa nada grave: una respuesta se acepta también en PENDIENTE y el barrido mira los dos estados. Es lo que dice
    dónde está atascado un encargo: PENDIENTE, en el outbox (el relay o RabbitMQ); ENCARGADO, en el maquetador."""

    def __init__(self, *, informes: IInformeCommandRepository, uow: IUnidadDeTrabajo):
        self.informes, self.uow = informes, uow

    def ejecutar(self, entrada: ConfirmarEncargosInputDTO) -> int:
        with self.uow:
            return self.informes.confirmar_encargos(list(entrada.trabajo_ids))
