# informes/infrastructure/pdf/maquetador_en_sombra.py — modo sombra (ejercicio 1 del módulo 118)
#
# El paso del strangler fig entre «solo el local» y «solo el maquetador»: el PDF que se usa sigue siendo el del
# principal (el local), y el de la sombra (gRPC) se hace también y solo se COMPARA. Así se ve con tráfico real si el
# servicio nuevo dice lo mismo, antes de que nadie dependa de él. Se compara el texto (pypdfium2), no los bytes: cada
# PDF lleva su fecha de creación.
#
# La sombra nunca afecta a quien pidió el PDF: si falla o dice otra cosa, se registra (log y la métrica
# informes.maquetador.sombra, con resultado=igual|distinto|error) y se devuelve el del principal. Es síncrona: tarda lo
# que tarde la sombra, así que el container la pone en el worker (nadie esperando) y no en la vista previa.
import difflib
import logging
import random

import pypdfium2 as pdfium
from opentelemetry import metrics

from informes.application.ports.i_maquetador import IMaquetador
from informes.domain.read_models.datos_del_informe import DatosDelInforme

logger = logging.getLogger(__name__)
comparados = metrics.get_meter("gastos.informes").create_counter(
    "informes.maquetador.sombra", description="PDF del maquetador comparados con los del local, por resultado"
)


def texto(pdf: bytes) -> str:
    documento = pdfium.PdfDocument(pdf)
    try:
        return "\n".join(p.get_textpage().get_text_range() for p in documento)
    finally:
        documento.close()


class MaquetadorEnSombra(IMaquetador):
    def __init__(self, principal: IMaquetador, sombra: IMaquetador, *, muestreo: float = 1.0):
        self.principal, self.sombra, self.muestreo = principal, sombra, muestreo

    def pdf(self, datos: DatosDelInforme, idioma: str | None = None) -> bytes:
        pdf = self.principal.pdf(datos, idioma)  # si falla el principal, falla como siempre: la sombra ni se llama
        if random.random() < self.muestreo:  # muestreo < 1: en producción, una parte del tráfico basta
            self._comparar(pdf, datos, idioma)
        return pdf

    def _comparar(self, pdf: bytes, datos: DatosDelInforme, idioma: str | None) -> None:
        try:
            esperado, obtenido = texto(pdf), texto(self.sombra.pdf(datos, idioma))
        except Exception:  # la sombra no puede romper nada: ni un maquetador caído ni un PDF ilegible
            logger.warning("Modo sombra: la sombra ha fallado", exc_info=True)
            comparados.add(1, {"resultado": "error"})
            return
        if esperado == obtenido:
            comparados.add(1, {"resultado": "igual"})
            return
        comparados.add(1, {"resultado": "distinto"})
        diferencia = difflib.unified_diff(esperado.splitlines(), obtenido.splitlines(), "local", "maquetador", n=0)
        # Solo las líneas que cambian, y como mucho 20: el log no debe llevar el informe entero (son datos personales)
        logger.warning("Modo sombra: el PDF del maquetador dice otra cosa\n%s", "\n".join(list(diferencia)[:20]))
