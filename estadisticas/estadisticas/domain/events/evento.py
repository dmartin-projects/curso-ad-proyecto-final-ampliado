# estadisticas/domain/events/evento.py — cualquiera de los eventos que publica Gastos (módulos 89 y 92)
#
# Un alias de tipo (una unión), no una clase: el use case los distingue con `match` (PEP 634).
from estadisticas.domain.events.membresia_eliminada_event import MembresiaEliminadaEvent
from estadisticas.domain.events.membresia_guardada_event import MembresiaGuardadaEvent
from estadisticas.domain.events.movimiento_eliminado_event import MovimientoEliminadoEvent
from estadisticas.domain.events.movimiento_guardado_event import MovimientoGuardadoEvent
from estadisticas.domain.events.sesion_cerrada_event import SesionCerradaEvent

Evento = (
    MovimientoGuardadoEvent
    | MovimientoEliminadoEvent
    | MembresiaGuardadaEvent
    | MembresiaEliminadaEvent
    | SesionCerradaEvent  # módulo 92
)
