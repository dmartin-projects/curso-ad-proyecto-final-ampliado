# informes/application/encargar_informe_use_case/dtos/encargo_output_dto.py (módulo 122)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EncargoOutputDTO:
    informe_id: int
    trabajo_id: str
    nuevo: bool  # False: ya había uno en curso, y se queda ese (no sale otro encargo)
