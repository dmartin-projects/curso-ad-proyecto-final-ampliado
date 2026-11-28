"""El PDF del mes con Jinja2, Babel y WeasyPrint (módulo 118): el mismo texto que el de Django."""

from dataclasses import replace

from babel.messages.extract import extract_from_file

from maquetador.domain.enums.idioma import Idioma
from maquetador.infrastructure.pdf import generador_weasyprint
from maquetador.infrastructure.pdf.generador_weasyprint import PLANTILLAS, GeneradorWeasyPrint
from maquetador.infrastructure.pdf.traducciones import traducciones
from tests.fakes.datos import datos_de_octubre, estadisticas_de_octubre
from tests.infrastructure.conftest import texto_pdf


def test_el_pdf_lleva_el_resumen_y_los_movimientos_agrupados(generado):
    contenido = GeneradorWeasyPrint().pdf(datos_de_octubre(), Idioma.ES, generado)

    assert contenido.startswith(b"%PDF-")
    texto = texto_pdf(contenido)
    assert "Informe mensual" in texto and "Casa · Octubre 2026" in texto  # también la cabecera de página
    assert "1\xa0254,50 €" in texto  # los miles con espacio duro, como floatformat:"2g" de Django en español
    assert "+12,3 %" in texto  # 12,25 → 12,3: la mitad, hacia arriba (como floatformat)
    assert "02/10/2026 Muebles Común -1\xa0234,50 €" in texto and "05/10/2026 Cine Común -20,00 €" in texto
    assert "Sin categoría" in texto and "Comida 1\xa0000,00 € 1\xa0234,50 € 123" in texto
    assert "Generado el 1 de noviembre de 2026 a las 07:00." in texto and "Página 1 / 1" in texto


def test_en_ingles_con_sus_textos_y_sus_formatos(generado):
    texto = texto_pdf(GeneradorWeasyPrint().pdf(datos_de_octubre(), Idioma.EN, generado))

    assert "Monthly report" in texto and "Casa · October 2026" in texto
    assert "10/02/2026 Muebles Común -1,234.50 €" in texto and "Uncategorized" in texto
    # Según la versión de CLDR, Babel separa «AM» con un espacio estrecho (U+202F) o con uno normal
    assert "Generated on Nov 1, 2026, 7:00\u202fAM." in texto or "Generated on Nov 1, 2026, 7:00 AM." in texto


def test_el_nombre_del_hogar_es_texto_no_html(generado):
    html = GeneradorWeasyPrint().html(datos_de_octubre(hogar="<b>Casa</b>"), Idioma.ES, generado)
    assert "&lt;b&gt;Casa&lt;/b&gt;" in html and "<b>Casa</b>" not in html  # autoescape


def test_sin_movimientos_ni_gastos(generado):
    datos = datos_de_octubre()
    vacio = replace(datos, resumen=replace(datos.resumen, por_categoria=(), presupuestos=()), movimientos=())
    texto = texto_pdf(GeneradorWeasyPrint().pdf(vacio, Idioma.ES, generado))
    assert "Sin gastos este mes." in texto and "No hay movimientos este mes." in texto
    assert "Presupuestos" not in texto


def test_todas_las_cadenas_de_la_plantilla_estan_traducidas():
    """Las que saca `pybabel extract` (babel.cfg) tienen su traducción en cada catálogo."""
    cadenas = {m[1] for m in extract_from_file("jinja2.ext:babel_extract", PLANTILLAS / "mensual.html", options={})}
    assert len(cadenas) == 25  # 20 del 118 y 5 de la sección de estadísticas (119)
    ingles = traducciones(Idioma.EN)
    assert [c for c in cadenas if ingles.gettext(c) == c and c != "Balance"] == []


def test_el_pdf_no_pide_nada_fuera_ni_al_disco(monkeypatch, generado):
    """Una URL que acabara en el HTML o el CSS no sale del contenedor (SSRF) ni lee sus archivos: solo data:."""
    import urllib.request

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
    monkeypatch.setattr(generador_weasyprint.GeneradorWeasyPrint, "html", lambda *a: html)

    assert GeneradorWeasyPrint().pdf(datos_de_octubre(), Idioma.ES, generado).startswith(b"%PDF-")
    assert pedidas == []


# ── Módulo 119: la sección de estadísticas ──
def test_con_estadisticas_la_seccion_de_los_seis_meses(generado):
    datos = replace(datos_de_octubre(), estadisticas=estadisticas_de_octubre())
    texto = texto_pdf(GeneradorWeasyPrint().pdf(datos, Idioma.ES, generado))
    assert "Los últimos seis meses" in texto and "Mayo 2026 900,00 € 2\xa0000,00 € 1\xa0100,00 €" in texto
    assert "Octubre 2026 1\xa0254,50 €" in texto
    assert "El día de la semana con más gasto: viernes, 72,30 € de media." in texto
    en = texto_pdf(GeneradorWeasyPrint().pdf(datos, Idioma.EN, generado))
    assert "The last six months" in en and "The day of the week with the most spending: Friday, 72.30 €" in en


def test_sin_estadisticas_ni_seccion_ni_nota_y_si_no_llegaron_la_nota(generado):
    sin = texto_pdf(GeneradorWeasyPrint().pdf(datos_de_octubre(), Idioma.ES, generado))
    assert "seis meses" not in sin and "no estaban disponibles" not in sin  # la vista previa: no se pidieron
    no_llegaron = replace(datos_de_octubre(), estadisticas_no_disponibles=True)
    texto = texto_pdf(GeneradorWeasyPrint().pdf(no_llegaron, Idioma.ES, generado))
    assert "Las estadísticas no estaban disponibles al generar este informe." in texto and "seis meses" not in texto
