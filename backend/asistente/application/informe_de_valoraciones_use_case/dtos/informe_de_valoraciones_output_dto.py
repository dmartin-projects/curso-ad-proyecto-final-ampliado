# asistente/application/informe_de_valoraciones_use_case/dtos/informe_de_valoraciones_output_dto.py (módulo 103)
from dataclasses import dataclass

from asistente.domain.read_models.valoracion_pendiente import ValoracionPendiente
from asistente.domain.read_models.valoraciones_de_version import ValoracionesDeVersion


@dataclass(frozen=True, slots=True)
class InformeDeValoracionesOutputDTO:
    por_version: tuple[ValoracionesDeVersion, ...]
    pendientes: tuple[ValoracionPendiente, ...]
