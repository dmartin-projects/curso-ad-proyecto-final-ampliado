# maquetador/infrastructure/pdf/formatos.py — números y fechas de la plantilla, por idioma (módulo 118)
#
# Los nombres de los meses y los patrones de fecha, de Babel (CLDR). Los números, con los separadores de la tabla:
# 🔎 Babel 2.18 escribe 1254,5 en español «1.254,50» (CLDR: punto para los miles), y la plantilla de Django
# (floatformat:"2g", módulo 78), «1 254,50» (espacio duro: THOUSAND_SEPARATOR de django/conf/locale/es). Mientras
# Gastos pasa de un maquetador a otro, el PDF tiene que decir lo mismo con los dos (un test compara su texto): se
# queda la regla de Django. Y su redondeo: floatformat redondea la mitad hacia arriba (ROUND_HALF_UP); Decimal, por
# defecto, al par (2,25 → 2,2).
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from babel.dates import format_date, format_datetime, get_day_names

from maquetador.domain.enums.idioma import Idioma


@dataclass(frozen=True, slots=True)
class Formato:
    decimal: str
    miles: str
    fecha_corta: str  # patrones de Babel (LDML)
    fecha_y_hora: str


FORMATOS = {
    Idioma.ES: Formato(",", "\xa0", "dd/MM/y", "d 'de' MMMM 'de' y 'a las' HH:mm"),  # SHORT_DATE y DATETIME de Django
    Idioma.EN: Formato(".", ",", "MM/dd/y", "MMM d, y, h:mm a"),
}


class Formateador:
    """Las funciones que usa la plantilla, ya con su idioma: importe(x), decimal(x, 1), mes(fecha)…"""

    def __init__(self, idioma: Idioma):
        self.idioma, self.formato = idioma, FORMATOS[idioma]

    def decimal(self, valor: Decimal, decimales: int = 2, *, miles: bool = False) -> str:
        redondeado = valor.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
        texto = f"{redondeado:,.{decimales}f}" if miles else f"{redondeado:.{decimales}f}"
        return texto.translate(str.maketrans({",": self.formato.miles, ".": self.formato.decimal}))

    def importe(self, valor: Decimal) -> str:
        return self.decimal(valor, 2, miles=True)

    def mes(self, dia_1: date) -> str:
        """«Octubre 2026»: el nombre del mes solo (LLLL), con mayúscula como capfirst."""
        texto = format_date(dia_1, "LLLL y", locale=self.idioma)
        return texto[:1].upper() + texto[1:]

    def fecha(self, dia: date) -> str:
        return format_date(dia, self.formato.fecha_corta, locale=self.idioma)

    def fecha_y_hora(self, momento: datetime) -> str:
        return format_datetime(momento, self.formato.fecha_y_hora, tzinfo=momento.tzinfo, locale=self.idioma)

    def dia_de_la_semana(self, dia: int) -> str:
        """Módulo 119: «viernes» (1 = lunes, ISO). Babel cuenta desde 0 = lunes, como WEEKDAYS de Django."""
        return get_day_names("wide", locale=self.idioma)[dia - 1]
