# asistente/application/borrar_documento_use_case/dtos/borrar_documento_input_dto.py (módulo 100b)
from dataclasses import dataclass

from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class BorrarDocumentoInputDTO:
    hogar_id: int
    actor: Actor
    documento_id: int
