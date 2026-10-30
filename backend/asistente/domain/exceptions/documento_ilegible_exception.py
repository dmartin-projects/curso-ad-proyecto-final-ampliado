# asistente/domain/exceptions/documento_ilegible_exception.py (módulo 100b)
from core.domain.exceptions.dominio_exception import DominioException


class DocumentoIlegibleException(DominioException):
    """No se ha podido sacar texto: un PDF roto o cifrado, un Word que no lo es, un escaneado en blanco. No es un fallo
    del sistema: el documento queda ILEGIBLE con este motivo, y la persona lo ve en la lista."""

    codigo = "documento_ilegible"
    status = 422
    mensaje = "No se ha podido leer el documento."
