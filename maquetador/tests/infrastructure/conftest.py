from datetime import datetime
from zoneinfo import ZoneInfo

import pypdfium2 as pdfium
import pytest

GENERADO = datetime(2026, 11, 1, 7, 0, tzinfo=ZoneInfo("Europe/Madrid"))
SECRETO = "secreto-de-los-tests-de-32-caracteres"
AUTORIZADO = (("authorization", f"Bearer {SECRETO}"),)


def texto_pdf(contenido: bytes) -> str:
    """El texto del PDF, como en los tests del 78: los bytes no se comparan (llevan la fecha de creación)."""
    pdf = pdfium.PdfDocument(contenido)
    try:
        return "\n".join(p.get_textpage().get_text_range() for p in pdf)
    finally:
        pdf.close()


@pytest.fixture
def generado():
    return GENERADO
