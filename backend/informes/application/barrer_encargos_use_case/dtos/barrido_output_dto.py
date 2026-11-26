# informes/application/barrer_encargos_use_case/dtos/barrido_output_dto.py (módulo 122)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BarridoOutputDTO:
    reenviados: tuple[str, ...] = ()  # trabajo_id
    fallidos: tuple[str, ...] = ()
