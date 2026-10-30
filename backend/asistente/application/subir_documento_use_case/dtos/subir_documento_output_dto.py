# asistente/application/subir_documento_use_case/dtos/subir_documento_output_dto.py (módulo 100b)
from dataclasses import dataclass

from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO


@dataclass(frozen=True, slots=True)
class SubirDocumentoOutputDTO:
    documento: DocumentoOutputDTO
    repetido: bool  # ya estaba (el mismo archivo): se devuelve ese, sin otra copia ni otro indexado
