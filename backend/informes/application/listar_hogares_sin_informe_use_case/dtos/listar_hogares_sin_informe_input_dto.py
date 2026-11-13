# informes/application/listar_hogares_sin_informe_use_case/dtos/listar_hogares_sin_informe_input_dto.py (módulo 88)
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ListarHogaresSinInformeInputDTO:
    ahora: datetime  # con zona (la del reloj): en cada zona horaria se mira qué hora es allí
