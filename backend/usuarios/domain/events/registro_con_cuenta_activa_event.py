# usuarios/domain/events/registro_con_cuenta_activa_event.py (módulo 88)
from dataclasses import dataclass


@dataclass(frozen=True)
class RegistroConCuentaActivaEvent:
    """→ el email "Ya tienes una cuenta", con un enlace para elegir otra contraseña (lo genera la task)."""

    usuario_id: int
