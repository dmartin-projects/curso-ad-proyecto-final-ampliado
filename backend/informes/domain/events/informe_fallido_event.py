# informes/domain/events/informe_fallido_event.py (módulo 122)
from dataclasses import dataclass

from core.domain.vo.mes import Mes


@dataclass(frozen=True)
class InformeFallidoEvent:
    """El encargo no va a salir: la compensación. Se borra lo que el maquetador hubiera subido (`entrega`), la
    coordinadora puede volver a encargarlo y se avisa a quien lo pidió (o a los miembros, si era el del día 1)."""

    informe_id: int
    hogar_id: int
    mes: Mes
    pedido_por_id: int | None
    motivo: str
    entrega: str  # la clave del PDF de ese trabajo (puede no existir)
