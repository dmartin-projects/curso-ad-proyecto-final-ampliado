# asistente/application/revisar_valoracion_use_case/revisar_valoracion_use_case.py (módulo 103)
from asistente.application.revisar_valoracion_use_case.dtos.revisar_valoracion_input_dto import (
    RevisarValoracionInputDTO,
)
from asistente.application.revisar_valoracion_use_case.i_revisar_valoracion_use_case import IRevisarValoracionUseCase
from asistente.domain.repositories.i_valoracion_command_repository import IValoracionCommandRepository
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo


class RevisarValoracionUseCase(IRevisarValoracionUseCase):
    def __init__(self, *, valoraciones: IValoracionCommandRepository, uow: IUnidadDeTrabajo):
        self.valoraciones, self.uow = valoraciones, uow

    def ejecutar(self, entrada: RevisarValoracionInputDTO) -> None:
        with self.uow:
            valoracion = self.valoraciones.obtener(entrada.valoracion_id)
            valoracion.revisar(entrada.estado)
            self.valoraciones.guardar(valoracion)
