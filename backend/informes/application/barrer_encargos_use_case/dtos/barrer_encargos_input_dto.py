# informes/application/barrer_encargos_use_case/dtos/barrer_encargos_input_dto.py (módulo 122)
from dataclasses import dataclass


@dataclass(frozen=True)
class BarrerEncargosInputDTO:
    limite: int = 100  # por pasada: el siguiente barrido sigue con los demás
