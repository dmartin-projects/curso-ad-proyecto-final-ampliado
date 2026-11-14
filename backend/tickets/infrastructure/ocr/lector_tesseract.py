# tickets/infrastructure/ocr/lector_tesseract.py — ILectorDeTickets: texto con Tesseract (imágenes) o la capa de
# texto del PDF (módulos 74 y 88)
#
# Todo es local y gratis. Se ejecuta en el worker de la cola "ocr" (CPU), nunca en la petición. `Lectura` y
# MIN_CARACTERES son del dominio; LectorTesseract, al final, es el adapter.

import io

import pypdfium2 as pdfium
import pytesseract
from opentelemetry import trace
from PIL import Image, ImageOps

from tickets.application.ports.i_lector_de_tickets import ILectorDeTickets
from tickets.domain.vo.lectura import MIN_CARACTERES, Lectura

LADO_MINIMO = 1500  # Tesseract lee mal el texto pequeño: se amplía la imagen
# Techos de lo que FABRICAMOS nosotros: MAX_IMAGE_PIXELS de Pillow mira el archivo subido, no la imagen ampliada ni
# la página renderizada. Sin ellos, un PNG de 50 × 50.000 px (unos KB, 2,5 megapíxeles: pasa todos los controles) se
# ampliaba ×30 hasta 1500 × 1.500.000 px (más de 2 GB en memoria), y un PDF con una página de 5 × 5 metros
# renderizado a 200 ppp, igual. El worker moría por memoria y, con reject_on_worker_lost, el mensaje volvía a la cola
FACTOR_MAXIMO = 4
MAX_PIXELES = 40_000_000  # 40 megapíxeles en escala de grises: 40 MB, de sobra para un ticket a 300 ppp
MAX_LADO_PDF = 6000  # px de la página renderizada (un A4 a 200 ppp son 1654 × 2339)
tracer = trace.get_tracer("gastos.tickets")  # módulo 84: sin OpenTelemetry activo, no hace nada


def _preparar(imagen: Image.Image) -> Image.Image:
    imagen = ImageOps.exif_transpose(imagen)  # fotos del móvil giradas
    imagen = ImageOps.grayscale(imagen)
    imagen = ImageOps.autocontrast(imagen, cutoff=1)
    if (lado := min(imagen.size)) < LADO_MINIMO:
        # Ampliar, pero con techo: como mucho ×4, y nunca más de MAX_PIXELES en total
        factor = min(LADO_MINIMO / lado, FACTOR_MAXIMO, (MAX_PIXELES / (imagen.width * imagen.height)) ** 0.5)
        if factor > 1:
            ancho, alto = round(imagen.width * factor), round(imagen.height * factor)
            imagen = imagen.resize((ancho, alto), Image.Resampling.LANCZOS)
    return imagen


def _escala(pagina) -> float:
    """200 ppp, salvo que la página sea enorme: entonces, la que deja su lado mayor en MAX_LADO_PDF."""
    ancho, alto = pagina.get_size()  # en puntos (1/72 de pulgada)
    return min(200 / 72, MAX_LADO_PDF / max(ancho, alto, 1))


def _png(imagen: Image.Image) -> bytes:
    salida = io.BytesIO()
    imagen.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


def leer_imagen(contenido: bytes) -> Lectura:
    with Image.open(io.BytesIO(contenido)) as original:
        imagen = _preparar(original)
    # --psm 4: una columna de texto de tamaños variables (justo un ticket)
    texto = pytesseract.image_to_string(imagen, lang="spa", config="--psm 4", timeout=60)
    return Lectura(texto=texto, imagen_png=_png(imagen))


def leer_pdf(contenido: bytes) -> Lectura:
    pdf = pdfium.PdfDocument(contenido)
    try:
        pagina = pdf[0]
        texto = pagina.get_textpage().get_text_range()  # ticket electrónico: ya trae texto
        imagen = pagina.render(scale=_escala(pagina)).to_pil()  # 200 ppp, con techo
        if len(texto.strip()) < MIN_CARACTERES:  # PDF escaneado: no hay capa de texto → OCR
            return leer_imagen(_png(imagen))
        return Lectura(texto=texto, imagen_png=_png(imagen))
    finally:
        pdf.close()


def leer(contenido: bytes, tipo: str) -> Lectura:
    return leer_pdf(contenido) if tipo == "application/pdf" else leer_imagen(contenido)


class LectorTesseract(ILectorDeTickets):
    """El span "ticket.ocr" (módulo 84) es de este adapter: la telemetría es infraestructura."""

    def leer(self, contenido: bytes, tipo_archivo: str) -> Lectura:
        with tracer.start_as_current_span("ticket.ocr") as span:
            lectura = leer(contenido, tipo_archivo)  # la función del módulo (los tests la sustituyen: es lenta)
            # Atributos para filtrar en Tempo: cuántos caracteres y si sirvió. NUNCA el texto (datos personales)
            span.set_attributes(
                {"ticket.tipo": tipo_archivo, "ocr.caracteres": len(lectura.texto), "ocr.util": lectura.es_util}
            )
        return lectura
