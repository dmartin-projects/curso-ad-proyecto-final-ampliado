# maquetador/application/ports/i_generador_de_pdf.py — la plantilla y el motor de PDF (módulo 118)
from abc import ABC, abstractmethod
from datetime import datetime

from maquetador.domain.enums.idioma import Idioma
from maquetador.domain.vo.datos_del_informe import DatosDelInforme


class IGeneradorDePdf(ABC):
    """Convierte los datos en el PDF, en un idioma. Una función pura: lo que pinta le llega entero en los argumentos
    (también la hora del pie), así que el mismo adapter vale en este proceso o en otro."""

    @abstractmethod
    def pdf(self, datos: DatosDelInforme, idioma: Idioma, generado: datetime) -> bytes: ...
