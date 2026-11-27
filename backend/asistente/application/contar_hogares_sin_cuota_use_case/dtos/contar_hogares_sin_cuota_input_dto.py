# asistente/application/contar_hogares_sin_cuota_use_case/dtos/contar_hogares_sin_cuota_input_dto.py (módulo 98)
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class ContarHogaresSinCuotaInputDTO:
    # Para todos los hogares: lo pide la métrica, no una persona. Con 0.8, los que ya han gastado el 80 % (ejercicio 2)
    fraccion: Decimal = Decimal(1)
