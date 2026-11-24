# informes/infrastructure/pdf/maquetador_weasyprint.py — IMaquetador: plantilla de Django + WeasyPrint (módulos 78 y 88)
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone, translation
from weasyprint import HTML, URLFetcher

from informes.application.ports.i_maquetador import IMaquetador
from informes.domain.read_models.datos_del_informe import DatosDelInforme


def contexto(datos: DatosDelInforme) -> dict:
    return {
        "hogar": datos.hogar,
        "resumen": datos.resumen,
        "movimientos": datos.movimientos,
        "generado": timezone.localtime(),
    }


class MaquetadorWeasyPrint(IMaquetador):
    """Solo maqueta: los datos llegan hechos, así que no lee la base de datos ni conoce otras apps."""

    def pdf(self, datos, idioma=None):
        with translation.override(idioma or settings.LANGUAGE_CODE):
            html = render_to_string("informes/mensual.html", contexto(datos))
        # Sin red ni disco: el informe no necesita nada de fuera (estilos y datos van dentro del HTML). Así, una URL
        # en el HTML o el CSS no podría pedir http://169.254.169.254/… (SSRF) ni leer file:///etc/… del servidor
        return HTML(string=html, url_fetcher=URLFetcher(allowed_protocols={"data"})).write_pdf()
