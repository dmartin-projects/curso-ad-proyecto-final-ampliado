# maquetador/application/ports/i_reloj.py — qué hora es (módulo 118)
from abc import ABC, abstractmethod
from datetime import datetime


class IReloj(ABC):
    """El momento de ahora, con su zona (la del servicio): el «Generado el …» del pie. Fijo en los tests."""

    @abstractmethod
    def ahora(self) -> datetime: ...
