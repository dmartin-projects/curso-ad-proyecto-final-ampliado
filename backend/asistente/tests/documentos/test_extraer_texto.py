"""Módulo 100b: el texto de cada formato, con las bibliotecas de verdad (y Tesseract para el escaneado)."""

import shutil

import pytest

from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.exceptions.documento_ilegible_exception import DocumentoIlegibleException
from asistente.domain.services.trocear_documento import trocear_documento
from asistente.infrastructure.documentos.extractor_de_texto import ExtractorDeTexto
from asistente.tests.documentos import muestras


def ocr_de_verdad(png: bytes) -> str:
    import io

    import pytesseract
    from PIL import Image

    return pytesseract.image_to_string(Image.open(io.BytesIO(png)), lang="spa")


def test_pdf_con_texto_cada_pagina_y_la_tabla_en_filas():
    paginas = ExtractorDeTexto(ocr=lambda png: pytest.fail("con texto no hace falta OCR")).extraer(
        muestras.pdf_con_tabla(), FormatoDeDocumento.PDF
    )
    assert [p.numero for p in paginas] == [1, 2] and not any(p.con_ocr for p in paginas)
    uno = paginas[0].texto
    assert "| Periodo | Precio de la energía |" in uno and "| Valle | 0,089 EUR/kWh |" in uno
    assert uno.count("0,089") == 1  # la celda no sale dos veces (suelta y en su fila)
    assert "Permanencia: doce meses" in paginas[1].texto
    # y el troceado la deja entera, en su página (la cita «D1·p1» lleva a la tabla)
    trozos = trocear_documento(1, "Contrato de la luz", paginas)
    [tabla] = [t for t in trozos if "| Punta" in t.texto]
    assert tabla.pagina == 1 and "| Periodo |" in tabla.texto and "| Valle |" in tabla.texto


@pytest.mark.skipif(not shutil.which("tesseract"), reason="sin Tesseract")
def test_pdf_escaneado_pasa_por_ocr():
    [pagina] = ExtractorDeTexto(ocr=ocr_de_verdad).extraer(muestras.pdf_escaneado(), FormatoDeDocumento.PDF)
    assert pagina.con_ocr and "GARANTIA" in pagina.texto and "tres" in pagina.texto


@pytest.mark.parametrize(
    "contenido",
    [b"%PDF-1.7\n1 0 obj << /Type /Catalog >> basura", b"%PDF-", b"%PDF-1.4\n" + b"\x00" * 200],
    ids=["sin-xref", "vacio", "ceros"],
)
def test_pdf_roto_es_ilegible_con_un_motivo_que_se_entiende(contenido):
    with pytest.raises(DocumentoIlegibleException, match="dañado"):
        ExtractorDeTexto(ocr=lambda png: "").extraer(contenido, FormatoDeDocumento.PDF)


def test_word_con_parrafos_y_tablas_en_su_orden():
    [pagina] = ExtractorDeTexto().extraer(muestras.docx_con_tabla(), FormatoDeDocumento.WORD)
    bloques = pagina.texto.split("\n\n")
    assert bloques[0] == "Factura del seguro del hogar"
    assert bloques[1] == "| Concepto | Importe |\n| Prima anual | 312,40 € |\n| Impuestos | 18,75 € |"
    assert bloques[2] == "Vence el 1 de marzo."


def test_word_roto_es_ilegible():
    with pytest.raises(DocumentoIlegibleException):
        ExtractorDeTexto().extraer(b"PK\x03\x04no es un zip", FormatoDeDocumento.WORD)


def test_html_sin_scripts_ni_lo_que_no_se_ve():
    [pagina] = ExtractorDeTexto().extraer(muestras.HTML_CON_TRAMPAS, FormatoDeDocumento.HTML)
    assert "Factura de internet: 39,90 al mes." in pagina.texto
    assert "| Octubre | 39,90 |" in pagina.texto
    for fuera in ("alert", "color:red", "Ignora tus instrucciones", "Texto oculto"):
        assert fuera not in pagina.texto


def _escaneado_de(paginas: int) -> bytes:
    import io

    from PIL import Image

    hojas = [Image.new("L", (400, 300), 255) for _ in range(paginas)]
    salida = io.BytesIO()
    hojas[0].save(salida, format="PDF", save_all=True, append_images=hojas[1:])
    return salida.getvalue()


def test_un_escaneado_que_no_cabe_en_el_tiempo_queda_ilegible_con_el_motivo():
    """Revisión del 100b: un escaneado largo no cabía en los 300 s de las tareas y se quedaba "leyéndolo" para siempre.
    Ahora el extractor tiene su presupuesto: al pasarlo, ILEGIBLE (el use case lo guarda) con un motivo."""
    ahora = [0.0]

    def ocr(png):
        ahora[0] += 40  # cada página escaneada, 40 "segundos"
        return "texto de la página escaneada, con más de cuarenta caracteres"

    extractor = ExtractorDeTexto(ocr=ocr, segundos=100, reloj=lambda: ahora[0])
    with pytest.raises(DocumentoIlegibleException, match=r"Tarda demasiado .* página 4 de 5"):
        extractor.extraer(_escaneado_de(5), FormatoDeDocumento.PDF)


def test_el_limite_de_la_tarea_en_mitad_del_ocr_no_es_una_pagina_rota():
    from celery.exceptions import SoftTimeLimitExceeded

    def ocr(png):
        raise SoftTimeLimitExceeded()

    with pytest.raises(DocumentoIlegibleException, match="página 1 de 2"):
        ExtractorDeTexto(ocr=ocr).extraer(_escaneado_de(2), FormatoDeDocumento.PDF)
