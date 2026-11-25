# informes/domain/exceptions/estadisticas_no_disponibles_exception.py (módulo 119)
from core.domain.exceptions.dominio_exception import DominioException


class EstadisticasNoDisponiblesException(DominioException):
    """La sección de estadísticas no se puede tener ahora (el servicio no contesta, su circuito está abierto o responde
    algo que no se esperaba). No para el informe: sale sin la sección y con una nota.

    `motivo` es para los logs (el destino, el código HTTP)."""

    codigo = "estadisticas_no_disponibles"
    status = 503
    mensaje = "Las estadísticas no están disponibles ahora."

    def __init__(self, motivo: str = ""):
        super().__init__()
        self.motivo = motivo
