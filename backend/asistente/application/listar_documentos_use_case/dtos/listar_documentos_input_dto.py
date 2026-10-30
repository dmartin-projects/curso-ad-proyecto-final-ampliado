# asistente/application/listar_documentos_use_case/dtos/listar_documentos_input_dto.py (módulo 100b)
from dataclasses import dataclass

from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class ListarDocumentosInputDTO:
    hogar_id: int
    actor: Actor
