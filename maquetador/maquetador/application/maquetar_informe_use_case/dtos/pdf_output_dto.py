# maquetador/application/maquetar_informe_use_case/dtos/pdf_output_dto.py (módulo 118)
from pydantic import BaseModel, ConfigDict


class PdfOutputDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    contenido: bytes  # el PDF entero: el adapter de entrada decide cómo enviarlo (gRPC, en trozos)
