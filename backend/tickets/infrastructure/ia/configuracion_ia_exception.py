# tickets/infrastructure/ia/configuracion_ia_exception.py (módulos 74 y 88)
from tickets.infrastructure.ia.ia_exception import IAException


class ConfiguracionIAException(IAException):
    """401/403/404: la clave, la URL o el modelo están mal configurados. No es cosa del ticket (todos fallarían):
    el ticket va a `error` (se puede reprocesar cuando se arregle) con un mensaje neutro, y el detalle, al log."""

    def __init__(self):
        super().__init__("El servicio de IA no está disponible. Podrás reprocesarlo más tarde.")
