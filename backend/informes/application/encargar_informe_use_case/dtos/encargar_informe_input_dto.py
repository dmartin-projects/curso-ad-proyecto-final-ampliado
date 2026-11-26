# informes/application/encargar_informe_use_case/dtos/encargar_informe_input_dto.py (módulo 122)
from dataclasses import dataclass

from core.domain.vo.mes import Mes


@dataclass(frozen=True)
class EncargarInformeInputDTO:
    hogar_id: int
    mes: Mes
    usuario_id: int | None = None  # None: Celery Beat, el día 1
    enviar: bool = True  # por email a los miembros, cuando esté
