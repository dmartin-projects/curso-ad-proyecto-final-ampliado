# asistente/application/cambiar_documento_use_case/dtos/cambiar_documento_input_dto.py (módulo 100b)
from dataclasses import dataclass

from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class CambiarDocumentoInputDTO:
    hogar_id: int
    actor: Actor
    documento_id: int
    nombre: str | None = None  # None: no cambia
    tipo: TipoDeDocumento | None = None
    visibilidad: VisibilidadDeDocumento | None = None
