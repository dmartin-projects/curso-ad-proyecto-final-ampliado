# informes/application/ver_vista_previa_use_case/dtos/ver_vista_previa_input_dto.py (módulo 118)
from dataclasses import dataclass

from core.domain.vo.actor import Actor
from core.domain.vo.mes import Mes


@dataclass(frozen=True)
class VerVistaPreviaInputDTO:
    hogar_id: int
    actor: Actor
    mes: Mes
    idioma: str | None = None  # None: el del proyecto (LANGUAGE_CODE)
