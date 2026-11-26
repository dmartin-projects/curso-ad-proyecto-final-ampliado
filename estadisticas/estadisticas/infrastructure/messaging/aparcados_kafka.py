# estadisticas/infrastructure/messaging/aparcados_kafka.py — IAparcados con un topic de Kafka, la dead letter queue
# (módulo 85, ejercicio 3; aquí desde el 89)
#
# Un mensaje que NUNCA se va a poder aplicar bloquearía su partición para siempre (falla, se rebobina, vuelve a
# fallar…). Se aparca en otro topic, con el error y de dónde venía, y se sigue.
import logging

from confluent_kafka import Consumer, KafkaError, Producer

from estadisticas.application.ports.i_aparcados import IAparcados
from estadisticas.application.shared.dtos.mensaje_input_dto import MensajeInputDTO

logger = logging.getLogger("estadisticas.consumidor")


def comprobar_topic(consumidor: Consumer, topic: str) -> None:
    """El topic de aparcados lo crea `manage.py crear_topics` (Django), con los demás: el consumidor lee y escribe,
    pero no crea topics. Si falta, mejor no arrancar que descubrirlo al aparcar el primer mensaje."""
    meta = consumidor.list_topics(topic, timeout=10).topics[topic]
    if meta.error is not None:  # UNKNOWN_TOPIC_OR_PART: no existe
        raise RuntimeError(f"Falta el topic {topic}: créalo con `manage.py crear_topics` ({meta.error})")


class AparcadosKafka(IAparcados):
    def __init__(self, conexion: dict, topic: str):
        self.conexion = conexion  # módulo 121: config_kafka() (SASL_SSL, su usuario)
        self.topic = topic
        self._productor: Producer | None = None  # se crea al aparcar el primero: casi nunca hace falta
        self._fallos: list[KafkaError] = []  # las entregas que han fallado desde el último confirmar()

    def _producir(self) -> Producer:
        if self._productor is None:
            self._productor = Producer({**self.conexion, "enable.idempotence": True})
        return self._productor

    def aparcar(self, mensaje: MensajeInputDTO, error: Exception) -> None:
        cabeceras = [(k, v.encode()) for k, v in mensaje.cabeceras.items()] + [
            ("error", repr(error)[:500].encode()),
            ("origen", f"{mensaje.topic}/{mensaje.particion}/{mensaje.offset}".encode()),
        ]
        self._producir().produce(
            self.topic, key=mensaje.clave.encode(), value=mensaje.valor, headers=cabeceras, on_delivery=self._entregado
        )
        logger.error("Mensaje aparcado %s/%s/%s: %r", mensaje.topic, mensaje.particion, mensaje.offset, error)

    def _entregado(self, error: KafkaError | None, _mensaje) -> None:
        if error is not None:  # demasiado grande, sin permiso, el topic borrado…
            self._fallos.append(error)

    def confirmar(self) -> None:
        # flush() devuelve cuántos quedan EN COLA. Un mensaje cuya entrega termina con error sale de la cola y no
        # cuenta: solo lo dice su on_delivery. Sin mirarlo, un aparcado perdido se daría por guardado
        pendientes = self._producir().flush(10)
        fallos, self._fallos = self._fallos, []
        if pendientes or fallos:
            raise RuntimeError(f"No se pudieron guardar los mensajes aparcados: {pendientes} sin entregar, {fallos}")
