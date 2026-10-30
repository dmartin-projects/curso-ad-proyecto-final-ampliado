# asistente/domain/enums/estado_de_documento.py — en qué punto está un documento del hogar (módulo 100b)
from enum import StrEnum


class EstadoDeDocumento(StrEnum):
    PENDIENTE = "pendiente"  # subido; el worker aún no lo ha leído e indexado
    INDEXADO = "indexado"  # el asistente ya puede buscar en él
    ILEGIBLE = "ilegible"  # no se ha podido sacar texto (PDF roto, una foto en blanco): con su motivo
