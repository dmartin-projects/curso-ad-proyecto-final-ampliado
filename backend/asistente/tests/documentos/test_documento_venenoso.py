"""Revisión del 100b: un documento que agota la memoria del worker cada vez que se abre (un "poison message")."""

import io

import pypdfium2 as pdfium
import pytest
from django.core.cache import cache
from PIL import Image

from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.exceptions.documento_ilegible_exception import DocumentoIlegibleException
from asistente.infrastructure.documentos import extractor_de_texto
from asistente.infrastructure.documentos.extractor_de_texto import ExtractorDeTexto
from asistente.infrastructure.tasks import indexar_documento_task
from asistente.tests.documentos import muestras


def test_una_pagina_enorme_se_renderiza_con_menos_resolucion(monkeypatch):
    monkeypatch.setattr(extractor_de_texto, "MAX_PIXELES", 1_000_000)
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(5000, 5000)  # puntos: a 300 ppp serían 437 millones de píxeles
    salida = io.BytesIO()
    pdf.save(salida)
    png = extractor_de_texto._png_de_pagina(salida.getvalue(), 0)
    ancho, alto = Image.open(io.BytesIO(png)).size
    assert ancho * alto <= 1_000_000


def test_un_docx_que_descomprimido_es_demasiado_grande_no_se_abre(monkeypatch):
    monkeypatch.setattr(extractor_de_texto, "MAX_DESCOMPRIMIDO", 1000)
    with pytest.raises(DocumentoIlegibleException, match="demasiado grande una vez descomprimido"):
        ExtractorDeTexto().extraer(muestras.docx_con_tabla(), FormatoDeDocumento.WORD)


class Indexar:
    def __init__(self):
        self.entradas = []

    def ejecutar(self, entrada):
        self.entradas.append(entrada)


@pytest.fixture
def indexar(monkeypatch):
    cache.clear()
    espia = Indexar()
    monkeypatch.setattr(indexar_documento_task.container, "indexar_documento", lambda: espia)
    return espia


def test_si_el_worker_muere_con_el_a_la_cuarta_entrega_se_renuncia(indexar):
    clave = "asistente:indexar:7:entregas"
    cache.set(clave, indexar_documento_task.ENTREGAS)  # tres entregas que no terminaron (el proceso murió)
    indexar_documento_task.indexar_documento(1, 7)
    assert indexar.entradas[0].renunciar == indexar_documento_task.MOTIVO_SIN_MEMORIA
    assert cache.get(clave) is None  # terminado: la próxima vez, de cero


def test_una_entrega_normal_no_renuncia_y_no_deja_cuenta(indexar):
    indexar_documento_task.indexar_documento(1, 7)
    indexar_documento_task.indexar_documento(1, 7)
    assert [e.renunciar for e in indexar.entradas] == ["", ""]
