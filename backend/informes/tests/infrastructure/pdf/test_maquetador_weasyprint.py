"""El PDF del mes (módulos 78 y 88): plantilla de Django + WeasyPrint."""

from datetime import date

import pypdfium2 as pdfium
import pytest

from informes.infrastructure.pdf import maquetador_weasyprint as maquetador

pytestmark = pytest.mark.django_db
OCT = date(2026, 10, 1)


def texto_pdf(contenido: bytes) -> str:
    pdf = pdfium.PdfDocument(contenido)
    try:
        return "\n".join(p.get_textpage().get_text_range() for p in pdf)
    finally:
        pdf.close()


def test_el_pdf_lleva_el_resumen_y_los_movimientos_agrupados(hogar_con_datos):
    hogar, _ = hogar_con_datos

    contenido = maquetador.pdf(hogar, OCT, idioma="es")

    assert contenido.startswith(b"%PDF-")
    texto = texto_pdf(contenido)
    assert "Informe mensual" in texto and "Octubre 2026" in texto
    assert "Piso Ruzafa · Octubre 2026" in texto  # la cabecera de página (string-set)
    assert "1\xa0254,50 €" in texto  # gastos, con el formato español (separador de miles: espacio duro)
    assert "Muebles" in texto and "Sin categoría" in texto and "Página 1 / 1" in texto


def test_el_pdf_no_pide_nada_fuera_ni_al_disco(hogar_con_datos, monkeypatch):
    """Una URL que acabara en el HTML o el CSS no sale del servidor (SSRF) ni lee sus archivos: solo data:."""
    import urllib.request

    hogar, _ = hogar_con_datos
    pedidas = []
    abrir = urllib.request.OpenerDirector.open

    def registrar(self, peticion, *args, **kwargs):
        url = getattr(peticion, "full_url", peticion)
        if not url.startswith("data:"):
            pedidas.append(url)
        return abrir(self, peticion, *args, **kwargs)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", registrar)
    html = (
        '<link rel="stylesheet" href="http://169.254.169.254/latest/meta-data/x.css">'
        '<img src="file:///etc/hostname"><img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">'
    )
    monkeypatch.setattr(maquetador, "render_to_string", lambda *a, **k: html)

    assert maquetador.pdf(hogar, OCT).startswith(b"%PDF-")
    assert pedidas == []
