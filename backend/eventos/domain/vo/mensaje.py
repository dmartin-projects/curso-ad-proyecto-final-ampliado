# eventos/domain/vo/mensaje.py — un mensaje del outbox (módulos 85, 88 y 122)
from dataclasses import dataclass, field

from eventos.domain.enums.destino import Destino


@dataclass(frozen=True)
class Mensaje:
    """Un mensaje que saldrá por el relay.

    Hacia Kafka (eventos): a qué topic, con qué clave (misma clave → misma partición → mismo orden) y qué valor.
    Hacia RabbitMQ (comandos, módulo 122): `topic` es el exchange, `clave` la routing key y `propiedades`, las de AMQP
    que pone quien lo encarga (message_id, correlation_id, reply_to, expiration, headers…). El `user_id` no: lo pone
    el relay, que es quien se conecta (y el broker lo comprueba)."""

    topic: str
    clave: str
    tipo: str  # movimiento.creado, movimiento.actualizado, movimiento.eliminado, membresia.guardada… (o el `type` AMQP)
    valor: dict | None  # None = "tombstone": este objeto ya no existe
    destino: Destino = Destino.KAFKA
    propiedades: dict = field(default_factory=dict)
