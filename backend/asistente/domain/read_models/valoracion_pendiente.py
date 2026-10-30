# asistente/domain/read_models/valoracion_pendiente.py — un 👎 en la cola de revisión (módulo 103)
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ValoracionPendiente:
    """Lo justo para decidir si es un fallo del asistente: la pregunta, la respuesta y su trayectoria. Ni quién la hizo
    ni el resto de la conversación: la persona aceptó que se revisara ESTA respuesta, no su historial."""

    id: int
    creada: datetime
    prompt: str
    comentario: str
    pregunta: str
    respuesta: str
    tools: tuple[str, ...]  # las que llamó el agente para contestar, en orden (la trayectoria)
    vueltas: int  # llamadas al modelo: los turnos con tool calls, más el último
