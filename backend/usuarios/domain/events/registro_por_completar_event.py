# usuarios/domain/events/registro_por_completar_event.py (módulo 88)
from dataclasses import dataclass


@dataclass(frozen=True)
class RegistroPorCompletarEvent:
    """→ el email "Completa tu registro", cuando se confirme. Sin el enlace: lo genera la task que manda el email
    (los argumentos de una task se guardan en la tabla de la cola, y un enlace ahí valdría 3 días)."""

    usuario_id: int
