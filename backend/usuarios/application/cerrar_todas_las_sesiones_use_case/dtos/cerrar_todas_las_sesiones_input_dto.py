# usuarios/application/cerrar_todas_las_sesiones_use_case/dtos/cerrar_todas_las_sesiones_input_dto.py (módulo 92)
from dataclasses import dataclass


@dataclass(frozen=True)
class CerrarTodasLasSesionesInputDTO:
    usuario_id: int
