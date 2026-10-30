# asistente/application/indexar_documento_use_case/dtos/indexar_documento_output_dto.py (módulo 100b)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IndexarDocumentoOutputDTO:
    estado: str
    trozos: int
    cambiados: int  # nuevos o con otro texto: solo esos se escriben
    embebidos: int  # los que han cambiado (o eran de otro modelo): solo esos pasan por el modelo de embeddings
    borrados: int
    modelo: str
