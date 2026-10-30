# asistente/application/informe_de_valoraciones_use_case/informe_de_valoraciones_use_case.py (módulo 103)
from datetime import timedelta

from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_input_dto import (
    InformeDeValoracionesInputDTO,
)
from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_output_dto import (
    InformeDeValoracionesOutputDTO,
)
from asistente.application.informe_de_valoraciones_use_case.i_informe_de_valoraciones_use_case import (
    IInformeDeValoracionesUseCase,
)
from asistente.domain.repositories.i_valoracion_query_service import IValoracionQueryService
from core.application.ports.i_reloj import IReloj


class InformeDeValoracionesUseCase(IInformeDeValoracionesUseCase):
    def __init__(self, *, consultas: IValoracionQueryService, reloj: IReloj):
        self.consultas, self.reloj = consultas, reloj

    def ejecutar(self, entrada: InformeDeValoracionesInputDTO) -> InformeDeValoracionesOutputDTO:
        if entrada.dias < 1 or entrada.pendientes < 0:
            raise ValueError("`dias` empieza en 1 y `pendientes` no puede ser negativo.")
        desde = self.reloj.ahora() - timedelta(days=entrada.dias)
        return InformeDeValoracionesOutputDTO(
            self.consultas.por_version(desde), self.consultas.pendientes(entrada.pendientes)
        )
