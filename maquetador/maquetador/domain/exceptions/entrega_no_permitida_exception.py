# maquetador/domain/exceptions/entrega_no_permitida_exception.py (módulo 122)


class EntregaNoPermitidaException(ValueError):
    """La URL de subida del encargo no es de un almacenamiento permitido (MAQUETADOR_ENTREGAS). No se pide nada a esa
    URL: repetirlo no sirve, y hacerlo sería dejar que un mensaje decida a qué máquina llama el maquetador (SSRF)."""
