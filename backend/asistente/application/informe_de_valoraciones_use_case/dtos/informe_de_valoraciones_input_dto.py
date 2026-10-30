# asistente/application/informe_de_valoraciones_use_case/dtos/informe_de_valoraciones_input_dto.py (módulo 103)
from dataclasses import dataclass


@dataclass(frozen=True)
class InformeDeValoracionesInputDTO:
    dias: int = 7  # 👍 y 👎 de los últimos días, por versión del prompt
    pendientes: int = 20  # cuántos 👎 sin revisar, como mucho
