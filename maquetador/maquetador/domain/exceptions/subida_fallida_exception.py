# maquetador/domain/exceptions/subida_fallida_exception.py (módulo 122)


class SubidaFallidaException(Exception):
    """El PDF está hecho, pero no se ha podido dejar donde decía el encargo.

    `aqui`: vale la pena reintentarlo AQUÍ, con la misma URL (la red, un 5xx del almacenamiento). Si no (un 4xx: la URL
    caducó o la firma no vale), solo puede salir con un encargo nuevo, con otra URL: lo decide quien encargó."""

    def __init__(self, motivo: str, *, aqui: bool):
        super().__init__(motivo)
        self.motivo, self.aqui = motivo, aqui
