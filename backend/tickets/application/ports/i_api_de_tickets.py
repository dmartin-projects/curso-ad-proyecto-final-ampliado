# tickets/application/ports/i_api_de_tickets.py — la app vista desde la Lambda (módulo 86b)
from abc import ABC, abstractmethod

from tickets.domain.read_models.ticket_para_leer import TicketParaLeer
from tickets.domain.vo.datos_ticket import DatosTicket


class IApiDeTickets(ABC):
    """La Lambda no toca la base de datos ni S3 con sus permisos: pide el ticket a la API, descarga el archivo por su
    URL firmada y le devuelve lo leído. Los errores de red o un 5xx se propagan: la cola volverá a entregar el
    mensaje."""

    @abstractmethod
    def reclamar(self, ticket_id: int) -> TicketParaLeer | None:
        """None si no hay nada que hacer (ya terminado, borrado): el mensaje se da por bueno."""

    @abstractmethod
    def descargar(self, ticket: TicketParaLeer) -> bytes: ...

    @abstractmethod
    def entregar(
        self, ticket_id: int, *, texto: str, datos: DatosTicket | None = None, ilegible: str = "", fallo: str = ""
    ) -> str:
        """Lo leído (datos), o por qué no se pudo (ilegible: a revisar; fallo: a error). Devuelve el estado final."""
