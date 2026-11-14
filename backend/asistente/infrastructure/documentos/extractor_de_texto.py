# asistente/infrastructure/documentos/extractor_de_texto.py — IExtractorDeTexto: PDF, Word, HTML y texto (módulo 100b)
"""Página a página, con las TABLAS como filas `| a | b |` (el troceado no las parte por la mitad):

- PDF con texto: pdfplumber (las tablas, por sus líneas; el resto del texto, sin repetir lo que ya está en ellas).
- PDF escaneado (una página sin apenas texto): la página como imagen, al OCR de tickets (Tesseract, módulo 74).
- PDF roto o cifrado: DocumentoIlegibleException con un motivo que la persona entienda (no la traza de pdfminer).
- Word (.docx): párrafos y tablas en su orden; todo en una "página" (un .docx no tiene páginas hasta que se pinta).
- HTML: sin <script>, <style> ni lo que no se ve; las tablas, como filas.

Corre en el worker (cola "ocr"), nunca en la petición: un contrato escaneado de 30 páginas tarda minutos."""

import io
import logging
import re
import time
import zipfile
from collections.abc import Callable

import pdfplumber
import pypdfium2 as pdfium
from bs4 import BeautifulSoup
from celery.exceptions import SoftTimeLimitExceeded
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from asistente.application.ports.i_extractor_de_texto import IExtractorDeTexto
from asistente.domain.enums.formato_de_documento import FormatoDeDocumento
from asistente.domain.exceptions.documento_ilegible_exception import DocumentoIlegibleException
from asistente.domain.vo.pagina_de_texto import PaginaDeTexto

logger = logging.getLogger(__name__)
MIN_CARACTERES = 40  # menos en una página: escaneada (o en blanco), se pasa por OCR
MAX_PAGINAS = 200
MAX_PIXELES = 40_000_000  # una página, al renderizarla para el OCR (un A3 a 300 ppp son 35 millones)
MAX_DESCOMPRIMIDO = 100 * 1024 * 1024  # un .docx, una vez descomprimido: una "zip bomb" pesa poco y ocupa gigas
SEGUNDOS = 600  # lo que puede tardar en leerse un documento (el OCR, unos segundos por página escaneada)


def _fila(celdas) -> str:
    return "| " + " | ".join(" ".join((c or "").split()) for c in celdas) + " |"


def _tabla(filas) -> str:
    filas = [f for f in filas if any((c or "").strip() for c in f)]
    return "\n".join(_fila(f) for f in filas)


def _ocr_con_tickets(png: bytes) -> str:
    from tickets.infrastructure import container as tickets  # ACL, como el lector de adjuntos (módulo 97)

    return tickets.lector_de_tickets().leer(png, "image/png").texto


class ExtractorDeTexto(IExtractorDeTexto):
    """`segundos`: el presupuesto para leer UN documento. Pasado, es ILEGIBLE ("tarda demasiado") y no un documento
    que se queda "leyéndolo" para siempre: la tarea tiene su time limit un poco por encima (indexar_documento_task)."""

    def __init__(
        self,
        ocr: Callable[[bytes], str] = _ocr_con_tickets,
        *,
        segundos: float = SEGUNDOS,
        reloj: Callable[[], float] = time.monotonic,
    ):
        self.ocr, self.segundos, self.reloj = ocr, segundos, reloj

    def extraer(self, contenido, formato):
        if formato == FormatoDeDocumento.PDF:
            return self._pdf(contenido)
        if formato == FormatoDeDocumento.WORD:
            return [PaginaDeTexto(1, _docx(contenido))]
        if formato == FormatoDeDocumento.HTML:
            return [PaginaDeTexto(1, _html(contenido))]
        return [PaginaDeTexto(1, contenido.decode("utf-8", errors="replace"))]

    def _pdf(self, contenido: bytes) -> list[PaginaDeTexto]:
        try:
            pdf = pdfplumber.open(io.BytesIO(contenido))
        except Exception as e:  # pdfminer lanza de todo con un PDF roto (PDFSyntaxError, PSEOF, KeyError…)
            logger.info("PDF ilegible: %s", type(e).__name__)
            raise DocumentoIlegibleException("El PDF está dañado o protegido con contraseña.") from e
        paginas = []
        with pdf:
            if len(pdf.pages) > MAX_PAGINAS:
                raise DocumentoIlegibleException(f"Tiene más de {MAX_PAGINAS} páginas.")
            hasta = self.reloj() + self.segundos
            for numero, pagina in enumerate(pdf.pages, start=1):
                if self.reloj() > hasta:
                    raise _demasiado(self.segundos, numero, len(pdf.pages))
                try:
                    texto = _pagina_pdf(pagina)
                except SoftTimeLimitExceeded:  # el límite de la tarea, en mitad de una página: no es "una página rota"
                    raise _demasiado(self.segundos, numero, len(pdf.pages)) from None
                except Exception:  # una página rota no tira el resto
                    logger.info("Página %s del PDF ilegible", numero, exc_info=True)
                    texto = ""
                if len(texto.strip()) >= MIN_CARACTERES:
                    paginas.append(PaginaDeTexto(numero, texto))
                else:
                    try:
                        texto = self.ocr(_png_de_pagina(contenido, numero - 1))
                    except SoftTimeLimitExceeded:
                        raise _demasiado(self.segundos, numero, len(pdf.pages)) from None
                    paginas.append(PaginaDeTexto(numero, texto, con_ocr=True))
        return paginas


def _demasiado(segundos: float, numero: int, total: int) -> DocumentoIlegibleException:
    logger.info("Documento demasiado lento de leer: página %s de %s", numero, total)
    return DocumentoIlegibleException(
        f"Tarda demasiado en leerse (más de {round(segundos / 60)} minutos; iba por la página {numero} de {total}). "
        "Sube solo las páginas que importan, o un PDF con texto en vez de escaneado."
    )


def _pagina_pdf(pagina) -> str:
    tablas = pagina.find_tables()
    if not tablas:
        return pagina.extract_text() or ""
    # el texto FUERA de las tablas (si no, cada celda saldría dos veces: suelta y en su fila)
    fuera = pagina
    for t in tablas:
        fuera = fuera.outside_bbox(t.bbox)
    bloques = [(t.bbox[1], _tabla(t.extract())) for t in tablas]
    lineas = fuera.extract_text_lines() if hasattr(fuera, "extract_text_lines") else []
    bloques += [(linea["top"], linea["text"]) for linea in lineas]
    bloques.sort(key=lambda b: b[0])  # en el orden en que se leen, de arriba abajo
    texto, anterior_tabla = [], None
    for _, b in bloques:
        es_tabla = b.startswith("| ")
        if texto and (es_tabla or anterior_tabla):
            texto.append("")  # línea en blanco alrededor de cada tabla: es un bloque
        texto.append(b)
        anterior_tabla = es_tabla
    return "\n".join(texto)


def _png_de_pagina(contenido: bytes, indice: int) -> bytes:
    pdf = pdfium.PdfDocument(contenido)
    try:
        pagina = pdf[indice]
        ancho, alto = pagina.get_size()  # en puntos (1/72 de pulgada): un MediaBox enorme sería una imagen enorme
        escala = min(300 / 72, (MAX_PIXELES / max(ancho * alto, 1)) ** 0.5)  # 300 ppp, o menos si no cabe
        imagen = pagina.render(scale=escala).to_pil()
        salida = io.BytesIO()
        imagen.save(salida, format="PNG")
        return salida.getvalue()
    finally:
        pdf.close()


def _docx(contenido: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:  # lo que ocupará, antes de descomprimir nada
            if sum(i.file_size for i in z.infolist()) > MAX_DESCOMPRIMIDO:
                raise DocumentoIlegibleException("El archivo de Word es demasiado grande una vez descomprimido.")
        documento = Document(io.BytesIO(contenido))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise DocumentoIlegibleException("El archivo de Word está dañado.") from e
    bloques = []
    for elemento in documento.element.body.iterchildren():  # en su orden: párrafo, tabla, párrafo…
        if elemento.tag.endswith("}p"):
            texto = Paragraph(elemento, documento).text.strip()
            if texto:
                bloques.append(texto)
        elif elemento.tag.endswith("}tbl"):
            filas = [[c.text for c in fila.cells] for fila in Table(elemento, documento).rows]
            if tabla := _tabla(filas):
                bloques.append(tabla)
    return "\n\n".join(bloques)


def _html(contenido: bytes) -> str:
    sopa = BeautifulSoup(contenido, "html.parser")
    for oculto in sopa(["script", "style", "noscript", "template", "head", "svg", "iframe"]):
        oculto.decompose()
    for oculto in sopa.select('[hidden], [aria-hidden="true"], [style*="display:none"], [style*="display: none"]'):
        oculto.decompose()  # lo que no se ve tampoco se indexa: es donde se esconde una inyección (módulo 102)
    for tabla in sopa.find_all("table"):
        filas = [[c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])] for tr in tabla.find_all("tr")]
        tabla.replace_with(sopa.new_string("\n\n" + _tabla(filas) + "\n\n"))
    for bloque in sopa.find_all(["p", "div", "li", "h1", "h2", "h3", "h4", "br", "section", "article"]):
        bloque.insert_after(sopa.new_string("\n\n"))
    texto = sopa.get_text()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(linea.split()) for linea in texto.splitlines())).strip()
