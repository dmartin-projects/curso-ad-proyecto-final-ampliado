# eventos/application/publicar_pendientes_use_case/dtos/evento_publicado_output_dto.py (módulos 85, 88 y 122)
from dataclasses import dataclass
from datetime import datetime

from eventos.domain.bo.evento_pendiente import EventoPendiente


@dataclass(frozen=True, slots=True)
class EventoPublicadoOutputDTO:
    """Lo que necesita quien publica para sus métricas (qué, a qué topic y desde cuándo esperaba) y, de un comando, su
    tipo y su correlation_id: quien lo encargó se entera de que ya está en el broker (módulo 122)."""

    id: int
    topic: str
    creado: datetime
    tipo: str = ""
    correlacion: str = ""

    @classmethod
    def desde_bo(cls, p: EventoPendiente) -> "EventoPublicadoOutputDTO":
        m = p.mensaje
        return cls(
            id=p.id, topic=m.topic, creado=p.creado, tipo=m.tipo, correlacion=m.propiedades.get("correlation_id", "")
        )
