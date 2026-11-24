# maquetador/infrastructure/pdf/traducciones.py — los textos de la plantilla en cada idioma (módulo 118)
#
# Los msgid están en español (como en Django): el español no necesita catálogo. Los demás, en
# locale/<idioma>/LC_MESSAGES/maquetador.po. Se leen con Babel al primer uso y se compilan en memoria (write_mo): son
# una veintena de cadenas, y así no hay un .mo generado que olvidar en la imagen. Para sacar las cadenas nuevas de la
# plantilla: `uv run pybabel extract -F babel.cfg -o maquetador.pot .` y `uv run pybabel update …` (o a mano).
import io
from functools import cache
from gettext import NullTranslations
from pathlib import Path

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from babel.support import Translations

from maquetador.domain.enums.idioma import Idioma

LOCALE = Path(__file__).parent / "locale"


@cache
def traducciones(idioma: Idioma) -> NullTranslations:
    po = LOCALE / idioma / "LC_MESSAGES" / "maquetador.po"
    if not po.exists():
        return NullTranslations()  # el msgid tal cual
    with po.open("rb") as f:
        catalogo = read_po(f, locale=str(idioma))
    mo = io.BytesIO()
    write_mo(mo, catalogo)
    mo.seek(0)
    return Translations(mo, domain="maquetador")
