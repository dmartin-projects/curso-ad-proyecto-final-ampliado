# maquetador/infrastructure/pdf/generador_weasyprint.py — IGeneradorDePdf: Jinja2 + Babel + WeasyPrint (módulos 118
# y 119)
from datetime import datetime
from functools import cache
from itertools import groupby
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from weasyprint import HTML, URLFetcher

from maquetador.application.ports.i_generador_de_pdf import IGeneradorDePdf
from maquetador.domain.enums.idioma import Idioma
from maquetador.domain.vo.datos_del_informe import DatosDelInforme
from maquetador.infrastructure.pdf.formatos import Formateador
from maquetador.infrastructure.pdf.traducciones import traducciones

PLANTILLAS = Path(__file__).parent / "plantillas"


@cache
def entorno(idioma: Idioma) -> Environment:
    """Uno por idioma, con su catálogo instalado: las plantillas compiladas se reutilizan y dos llamadas en idiomas
    distintos no se pisan el gettext. autoescape: el nombre del hogar o un concepto con «<» se escriben como texto;
    StrictUndefined: una variable que falta es un error, no un hueco en el PDF."""
    e = Environment(
        loader=FileSystemLoader(PLANTILLAS),
        autoescape=select_autoescape(["html"]),
        undefined=StrictUndefined,
        extensions=["jinja2.ext.i18n"],
    )
    e.install_gettext_translations(traducciones(idioma), newstyle=True)  # newstyle: _("… %(fecha)s", fecha=…)
    return e


class GeneradorWeasyPrint(IGeneradorDePdf):
    def pdf(self, datos: DatosDelInforme, idioma: Idioma, generado: datetime) -> bytes:
        # Sin red ni disco: el informe no necesita nada de fuera (estilos y datos van dentro del HTML). Así, una URL
        # en el HTML o el CSS no podría pedir http://169.254.169.254/… (SSRF) ni leer file:///etc/… del contenedor
        html = self.html(datos, idioma, generado)
        return HTML(string=html, url_fetcher=URLFetcher(allowed_protocols={"data"})).write_pdf()

    def html(self, datos: DatosDelInforme, idioma: Idioma, generado: datetime) -> str:
        grupos = [(c, list(ms)) for c, ms in groupby(datos.movimientos, key=lambda m: m.categoria)]  # consecutivos
        return (
            entorno(idioma)
            .get_template("mensual.html")
            .render(
                idioma=idioma.value,
                hogar=datos.hogar,
                resumen=datos.resumen,
                grupos=grupos,
                estadisticas=datos.estadisticas,  # módulo 119
                estadisticas_no_disponibles=datos.estadisticas_no_disponibles,
                generado=generado,
                f=Formateador(idioma),
            )
        )
