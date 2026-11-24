# informes/domain/exceptions/maquetador_no_disponible_exception.py (módulo 118)
from core.domain.exceptions.dominio_exception import DominioException


class MaquetadorNoDisponibleException(DominioException):
    """El PDF no se puede hacer AHORA: el maquetador no está, está saturado, no ha llegado a tiempo o su circuito está
    abierto. Es transitorio: la tarea de Celery lo reintenta, y la vista previa responde 503 con Retry-After.

    `motivo` es para los logs (el destino, el código de gRPC): a quien llama a la API solo le llega el mensaje."""

    codigo = "maquetador_no_disponible"
    status = 503
    mensaje = (
        "La vista previa no se puede generar ahora. Pide el informe (POST …/informes/): se genera en segundo plano "
        "y te avisamos cuando esté."
    )
    cabeceras = {"Retry-After": "30"}  # lo que tarda el circuito en dejar probar otra vez (enfriamiento)

    def __init__(self, motivo: str = ""):
        super().__init__()
        self.motivo = motivo
