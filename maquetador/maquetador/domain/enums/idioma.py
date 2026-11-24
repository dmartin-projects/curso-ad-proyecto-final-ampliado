# maquetador/domain/enums/idioma.py — los idiomas en los que se maqueta (módulo 118)
from enum import StrEnum

from maquetador.domain.exceptions.idioma_no_soportado_exception import IdiomaNoSoportadoException


class Idioma(StrEnum):
    ES = "es"  # el de los textos de la plantilla (los msgid del catálogo)
    EN = "en"

    @classmethod
    def desde(cls, texto: str) -> "Idioma":
        """De "es", "en" o "" (el que no dice nada: español) al Idioma; otro, IdiomaNoSoportadoException."""
        try:
            return cls(texto or cls.ES)
        except ValueError:
            raise IdiomaNoSoportadoException(f"No se maqueta en {texto!r}: {', '.join(cls)}") from None
