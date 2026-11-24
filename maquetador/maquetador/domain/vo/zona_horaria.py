# maquetador/domain/vo/zona_horaria.py — una zona horaria de la base de datos IANA (ejercicio 2 del módulo 118)
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException


def zona_horaria(nombre: str) -> ZoneInfo:
    """De "Europe/Madrid" a su ZoneInfo; una que no existe es un dato inválido (INVALID_ARGUMENT), no un 500."""
    try:
        return ZoneInfo(nombre)
    except (ZoneInfoNotFoundError, ValueError):  # ValueError: "../x", una ruta en vez de un nombre
        raise DatosInvalidosException(f"Zona horaria {nombre!r}: no es una de la base de datos IANA") from None
