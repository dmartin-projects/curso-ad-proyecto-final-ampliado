# asistente/application/obtener_documento_use_case/dtos/obtener_documento_output_dto.py (módulo 100b)
from dataclasses import dataclass

from asistente.application.shared.dtos.documento_output_dto import DocumentoOutputDTO


@dataclass(frozen=True, slots=True)
class ObtenerDocumentoOutputDTO:
    documento: DocumentoOutputDTO
    url: str  # para descargarlo (en producción, firmada y con caducidad): el enlace de una cita [D12·p3]
