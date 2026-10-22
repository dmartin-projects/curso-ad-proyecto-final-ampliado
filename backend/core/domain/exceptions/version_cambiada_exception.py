# core/domain/exceptions/version_cambiada_exception.py — ediciones simultáneas (módulos 39 y 87)
from core.domain.exceptions.dominio_exception import DominioException


class VersionCambiadaException(DominioException):
    """Se edita una versión que ya no es la actual: otro la ha cambiado entretanto. Guardar pisaría su cambio."""

    codigo = "version_cambiada"
    status = 412  # Precondition Failed: el If-Match no se cumple
    mensaje = "Otra persona lo ha modificado mientras lo editabas. Vuelve a cargarlo."
