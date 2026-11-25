"""El PDF del mes (módulos 78 y 88): plantilla de Django + WeasyPrint."""

from datetime import date
from decimal import Decimal

import pypdfium2 as pdfium
import pytest

from core.domain.vo.mes import Mes
from informes.domain.read_models.datos_del_informe import (
    CategoriaDelInforme,
    DatosDelInforme,
    MovimientoDelInforme,
    ResumenDelInforme,
)
from informes.infrastructure.finanzas.datos_del_informe_en_finanzas import DatosDelInformeEnFinanzas
from informes.infrastructure.pdf import maquetador_weasyprint as maquetador
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint

OCT = date(2026, 10, 1)


def texto_pdf(contenido: bytes) -> str:
    pdf = pdfium.PdfDocument(contenido)
    try:
        return "\n".join(p.get_textpage().get_text_range() for p in pdf)
    finally:
        pdf.close()


@pytest.mark.django_db
def test_el_pdf_lleva_el_resumen_y_los_movimientos_agrupados(hogar_con_datos):
    hogar, _ = hogar_con_datos
    datos = DatosDelInformeEnFinanzas().del_mes(hogar.pk, Mes.de(OCT))

    contenido = MaquetadorWeasyPrint().pdf(datos, idioma="es")

    assert contenido.startswith(b"%PDF-")
    texto = texto_pdf(contenido)
    assert "Informe mensual" in texto and "Octubre 2026" in texto
    assert "Piso Ruzafa · Octubre 2026" in texto  # la cabecera de página (string-set)
    assert "1\xa0254,50 €" in texto  # gastos, con el formato español (separador de miles: espacio duro)
    assert "Muebles" in texto and "Sin categoría" in texto and "Página 1 / 1" in texto


def test_el_maquetador_solo_necesita_los_datos(time_machine):
    """Sin base de datos (el test no la tiene: una consulta fallaría): todo lo que pinta le llega en los datos."""
    time_machine.move_to("2026-11-01 07:00+01:00")
    resumen = ResumenDelInforme(
        mes=OCT,
        gastos=Decimal("20.00"),
        ingresos=Decimal("0"),
        balance=Decimal("-20.00"),
        variacion=None,
        por_categoria=(CategoriaDelInforme("Ocio", "#1e88e5", Decimal("20.00"), Decimal("100")),),
        presupuestos=(),
    )
    cine = MovimientoDelInforme(date(2026, 10, 5), "Cine", "Común", Decimal("-20.00"), "Ocio")
    datos = DatosDelInforme(hogar="Casa", resumen=resumen, movimientos=(cine,))

    texto = texto_pdf(MaquetadorWeasyPrint().pdf(datos, idioma="es"))

    assert "Casa · Octubre 2026" in texto and "05/10/2026 Cine Común -20,00 €" in texto
    assert "Generado el 1 de noviembre de 2026 a las 07:00." in texto


def test_el_pdf_no_pide_nada_fuera_ni_al_disco(monkeypatch):
    """Una URL que acabara en el HTML o el CSS no sale del servidor (SSRF) ni lee sus archivos: solo data:."""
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
    monkeypatch.setattr(maquetador, "render_to_string", lambda *a, **k: html)
    resumen = ResumenDelInforme(OCT, Decimal("0"), Decimal("0"), Decimal("0"), None, (), ())

    assert MaquetadorWeasyPrint().pdf(DatosDelInforme("Casa", resumen, ())).startswith(b"%PDF-")
    assert pedidas == []


# ── Módulo 119: la sección de estadísticas (y la nota cuando no llegan) ──
def test_la_seccion_de_estadisticas_y_la_nota():
    from dataclasses import replace

    from informes.tests.fakes.estadisticas_fake import estadisticas_de_octubre

    resumen = ResumenDelInforme(OCT, Decimal("0"), Decimal("0"), Decimal("0"), None, por_categoria=(), presupuestos=())
    datos = DatosDelInforme(hogar="Casa", resumen=resumen, movimientos=())

    texto = texto_pdf(MaquetadorWeasyPrint().pdf(replace(datos, estadisticas=estadisticas_de_octubre()), "es"))
    assert "Los últimos seis meses" in texto and "Mayo 2026 900,00 € 2\xa0000,00 € 1\xa0100,00 €" in texto
    assert "El día de la semana con más gasto: viernes, 72,30 € de media." in texto

    nota = texto_pdf(MaquetadorWeasyPrint().pdf(replace(datos, estadisticas_no_disponibles=True), "es"))
    assert "Las estadísticas no estaban disponibles al generar este informe." in nota and "seis meses" not in nota
    sin = texto_pdf(MaquetadorWeasyPrint().pdf(datos, "es"))
    assert "seis meses" not in sin and "no estaban disponibles" not in sin
