# oauth/domain/exceptions/intercambio_denegado_exception.py (módulo 123)
from core.domain.exceptions.dominio_exception import DominioException


class IntercambioDenegadoException(DominioException):
    """La política de token exchange dice que no. `error` es el código de RFC 6749/8693 con el que responde el token
    endpoint (unauthorized_client, invalid_target o invalid_scope); `mensaje`, el porqué (va a la auditoría)."""

    codigo = "intercambio_denegado"
    status = 400
    mensaje = "Este cliente no puede pedir ese token en nombre de nadie."

    def __init__(self, error: str, mensaje: str):
        super().__init__(mensaje)
        self.error = error
