# maquetador/domain/exceptions/idioma_no_soportado_exception.py (módulo 118)
from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException


class IdiomaNoSoportadoException(DatosInvalidosException):
    """Un idioma en el que el maquetador no tiene plantilla ni formatos."""
