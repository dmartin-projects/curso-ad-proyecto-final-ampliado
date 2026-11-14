# asistente/application/indexar_documento_use_case/dtos/indexar_documento_input_dto.py (módulo 100b)
from dataclasses import dataclass


@dataclass(frozen=True)
class IndexarDocumentoInputDTO:
    hogar_id: int
    documento_id: int
    reconstruir: bool = False  # borrar sus trozos y calcularlos de cero (otro modelo de embeddings, un arreglo)
    renunciar: str = ""  # un motivo: no leerlo y dejarlo ILEGIBLE (el worker ha muerto leyéndolo varias veces)
