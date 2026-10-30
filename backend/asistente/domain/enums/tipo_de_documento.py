# asistente/domain/enums/tipo_de_documento.py — de qué es un documento del hogar (módulo 100b)
from enum import StrEnum


class TipoDeDocumento(StrEnum):
    CONTRATO = "contrato"
    FACTURA = "factura"
    GARANTIA = "garantia"
    OTRO = "otro"
