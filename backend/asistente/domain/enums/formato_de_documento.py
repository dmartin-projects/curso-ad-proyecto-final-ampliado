# asistente/domain/enums/formato_de_documento.py — los formatos que se leen (módulo 100b)
from enum import StrEnum


class FormatoDeDocumento(StrEnum):
    PDF = "pdf"  # con capa de texto o escaneado (OCR)
    WORD = "docx"
    HTML = "html"  # una factura descargada de la web de la compañía, un correo guardado
    TEXTO = "txt"

    @classmethod
    def de_tipo_mime(cls, tipo: str) -> "FormatoDeDocumento | None":
        return {
            "application/pdf": cls.PDF,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": cls.WORD,
            "text/html": cls.HTML,
            "text/plain": cls.TEXTO,
        }.get(tipo.split(";", 1)[0].strip().lower())
