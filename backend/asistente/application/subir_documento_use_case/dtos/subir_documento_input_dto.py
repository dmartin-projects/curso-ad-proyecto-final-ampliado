# asistente/application/subir_documento_use_case/dtos/subir_documento_input_dto.py (módulo 100b)
from dataclasses import dataclass

from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from core.domain.vo.actor import Actor


@dataclass(frozen=True)
class SubirDocumentoInputDTO:
    hogar_id: int
    actor: Actor
    nombre: str
    tipo_mime: str  # el que dice el cliente; se comprueba con el contenido al leerlo
    contenido: bytes
    tipo: TipoDeDocumento = TipoDeDocumento.OTRO
    visibilidad: VisibilidadDeDocumento = VisibilidadDeDocumento.HOGAR
