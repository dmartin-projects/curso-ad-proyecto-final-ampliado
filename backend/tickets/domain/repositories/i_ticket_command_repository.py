# tickets/domain/repositories/i_ticket_command_repository.py — el lado de escritura de los tickets (módulo 88)
from abc import ABC, abstractmethod
from datetime import datetime

from tickets.domain.bo.ticket import Ticket
from tickets.domain.enums.estado_ticket import EstadoTicket


class ITicketCommandRepository(ABC):
    @abstractmethod
    def crear(self, ticket: Ticket, contenido: object) -> None:
        """Guarda el ticket y su archivo (`contenido`: el file-like que da el adapter de entrada). Le pone el id
        y el nombre del archivo. El mismo archivo dos veces en el hogar: TicketRepetidoException."""

    @abstractmethod
    def obtener(self, hogar_id: int, ticket_id: int, *, bloquear: bool = False) -> Ticket:
        """De ESE hogar, o TicketNoEncontradoException. `bloquear`: nadie más lo cambia hasta el final de la
        transacción."""

    @abstractmethod
    def bloquear(self, ticket_id: int) -> Ticket:
        """Para los procesos (no hay hogar que comprobar: el id viene de una tarea, no de fuera)."""

    @abstractmethod
    def reclamar(self, ticket_id: int) -> Ticket | None:
        """pendiente/procesando → procesando, un intento más, en una operación atómica. None si ya no hay nada
        que hacer (otra entrega de la misma tarea ya lo terminó)."""

    @abstractmethod
    def guardar(self, ticket: Ticket) -> None:
        """Actualiza el ticket y sus líneas."""

    @abstractmethod
    def guardar_texto(self, ticket_id: int, texto: str) -> None:
        """El texto del OCR, en cuanto se tiene: si la IA falla, el reintento no repite el OCR."""

    @abstractmethod
    def terminar_sin_gasto(self, ticket_id: int, estado: EstadoTicket, mensaje: str, ahora: datetime) -> bool:
        """Error o revisión a mano, SOLO si aún estaba sin terminar (UPDATE condicional). True si lo ha cambiado."""

    @abstractmethod
    def atascados(self, antes_de: datetime) -> list[tuple[int, int]]:
        """(id, intentos) de los pendientes o procesando que nadie toca desde `antes_de` (módulo 74)."""

    @abstractmethod
    def tocar(self, ticket_id: int, ahora: datetime) -> None:
        """Lo marca como visto: el siguiente barrido no lo vuelve a encolar mientras esta entrega no llegue."""

    @abstractmethod
    def reanudar(self, ticket_id: int, antes_de: datetime, ahora: datetime) -> bool:
        """Si sigue sin terminar y nadie lo toca desde `antes_de`: intentos a 0 y tocado (UPDATE condicional).
        True si lo ha hecho. Para que soporte lo vuelva a encolar sin esperar al barrido (módulo 79)."""

    @abstractmethod
    def leer_archivo(self, ticket: Ticket) -> bytes: ...

    @abstractmethod
    def url_del_archivo(self, ticket: Ticket) -> str:
        """Una URL firmada para descargar el archivo sin credenciales (módulo 86b: la Lambda). Caduca en minutos."""

    @abstractmethod
    def eliminar(self, ticket: Ticket) -> None: ...
