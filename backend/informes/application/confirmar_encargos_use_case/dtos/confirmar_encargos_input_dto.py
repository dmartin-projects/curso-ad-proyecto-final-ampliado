# informes/application/confirmar_encargos_use_case/dtos/confirmar_encargos_input_dto.py (módulo 122)
from dataclasses import dataclass


@dataclass(frozen=True)
class ConfirmarEncargosInputDTO:
    trabajo_ids: tuple[str, ...]
