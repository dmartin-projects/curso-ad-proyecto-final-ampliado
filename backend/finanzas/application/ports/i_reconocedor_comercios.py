# finanzas/application/ports/i_reconocedor_comercios.py — un servicio que usa la aplicación (módulos 70, 74, 87 y 88)
from abc import ABC, abstractmethod


class IReconocedorComercios(ABC):
    @abstractmethod
    def reconocer(self, hogar_id: int, texto: str) -> int | None:
        """El id del comercio de ESTE hogar que más se parece al texto ("MERCADONA SA 0042" → Mercadona), o None."""

    # ── Módulo 88: para los procesos (tickets, extractos), que apuntan con ApuntarMovimientosUseCase ──
    @abstractmethod
    def reconocer_o_crear(self, hogar_id: int, nombre: str, nif: str = "") -> tuple[int, str] | None:
        """(id, nombre comercial) del comercio de este hogar; si no lo conoce, se da de alta EN ESE HOGAR. None si el
        nombre está vacío.

        Cada hogar tiene sus comercios (el hogar es el tenant, módulo 70): lo que un hogar escribe o confirma no
        sale de él, ni como nombre ni como pista para reconocer los movimientos de otro.
        """

    @abstractmethod
    def categoria_habitual(self, hogar_id: int, comercio_id: int | None, sugerida: str = "") -> int | None:
        """La categoría que ESTE hogar suele poner a ese comercio; si no hay costumbre, la `sugerida` (por nombre)."""
