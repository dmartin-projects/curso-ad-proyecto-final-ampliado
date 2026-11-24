# maquetador/domain/exceptions/datos_invalidos_exception.py (módulo 118)


class DatosInvalidosException(ValueError):
    """Los datos del informe no se pueden maquetar tal como llegan. Por gRPC, INVALID_ARGUMENT: repetir no sirve."""
