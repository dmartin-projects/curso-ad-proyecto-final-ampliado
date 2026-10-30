# asistente/application/revisar_valoracion_use_case/dtos/revisar_valoracion_input_dto.py (módulo 103)
from dataclasses import dataclass

from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion


@dataclass(frozen=True)
class RevisarValoracionInputDTO:
    valoracion_id: int
    estado: EstadoDeValoracion  # CASO o DESCARTADA
