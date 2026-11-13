# usuarios/domain/events/recuperacion_pedida_event.py (módulo 88)
from dataclasses import dataclass


@dataclass(frozen=True)
class RecuperacionPedidaEvent:
    """→ el email con el enlace para elegir una contraseña nueva (lo genera la task)."""

    usuario_id: int
