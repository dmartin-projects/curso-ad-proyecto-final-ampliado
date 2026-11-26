# eventos/infrastructure/messaging/broker_rabbitmq.py — IBroker con kombu, para los comandos (módulo 122)
#
# El mismo relay que publica los eventos en Kafka publica los comandos en RabbitMQ: otro adapter del mismo port. Lo que
# cambia es el broker, no la garantía: un comando se marca como publicado solo cuando RabbitMQ lo confirma.
#
# Cada mensaje sale:
# - con publisher confirms (core/infrastructure/rabbitmq/conexion.py: confirm_publish): basic_publish espera el ack del
#   broker, que en una quorum queue llega cuando el mensaje está en disco. Un nack es una excepción;
# - con mandatory: si el exchange no lo lleva a ninguna cola (un binding que falta), el broker lo devuelve y también es
#   una excepción. Sin mandatory, RabbitMQ lo tiraría y confirmaría igual;
# - con `user_id` = el usuario de la conexión. RabbitMQ comprueba que es el mismo (si no, cierra el canal: 406
#   PRECONDITION_FAILED), así que quien consume sabe quién lo publicó sin firmar nada;
# - persistente (delivery_mode 2), con las propiedades que puso quien lo encargó y la traza en las cabeceras.
# Lo que se ve desde fuera (módulo 124): el span de publicación, hijo de la petición o la tarea que lo encargó (el
# traceparent guardado con el mensaje en el outbox); el RED del camino (red.py), con la espera de la confirmación
# incluida; y los logs, con el trabajo_id del mensaje (su correlation_id).
import json

from amqp.exceptions import AMQPError
from kombu import Producer
from kombu.exceptions import KombuError, OperationalError
from opentelemetry import context, propagate, trace
from opentelemetry.trace import SpanKind

from core.infrastructure.logging.correlacion import con_trabajo
from core.infrastructure.telemetry import red
from eventos.application.ports.i_broker import IBroker
from eventos.domain.bo.evento_pendiente import EventoPendiente
from eventos.domain.exceptions.publicacion_no_confirmada_exception import PublicacionNoConfirmadaException

tracer = trace.get_tracer("gastos.eventos")
PROPIEDADES = ("message_id", "correlation_id", "reply_to", "timestamp")  # las que pasan tal cual


class BrokerRabbitMQ(IBroker):
    """IBroker con una kombu.Connection (la de core/infrastructure/rabbitmq/conexion.py). `usuario`: el de la conexión,
    el que va en user_id."""

    def __init__(self, conexion, *, usuario: str, timeout: float = 10):
        self.conexion, self.usuario, self.timeout = conexion, usuario, timeout

    def publicar(self, lote: list[EventoPendiente]) -> None:
        try:
            canal = (
                self.conexion.channel()
            )  # uno por lote: tras un error de canal (403, 406) el siguiente empieza limpio
            try:
                productor = Producer(canal, auto_declare=False)  # la topología es de las definiciones, no del relay
                for p in lote:
                    self._uno(productor, p)
            finally:
                canal.close()
        except (AMQPError, KombuError, OperationalError, OSError) as e:
            # La conexión puede haber quedado rota (el broker se reinició): se suelta sin cerrarla (collect, no close: un
            # close la deja cerrada para siempre) y el siguiente lote abre otra con los mismos datos
            self.conexion.collect()
            raise PublicacionNoConfirmadaException(f"RabbitMQ: {type(e).__name__}: {e}") from e

    def _uno(self, productor: Producer, p: EventoPendiente) -> None:
        m, props = p.mensaje, p.mensaje.propiedades
        madre = propagate.extract({"traceparent": p.traceparent}) if p.traceparent else context.Context()
        with (
            con_trabajo(props.get("correlation_id")),
            red.medir(red.CLIENTE, red.AMQP, m.tipo, destino=m.topic),
            tracer.start_as_current_span(
                f"publish {m.topic}",
                context=madre,
                kind=SpanKind.PRODUCER,
                attributes={
                    "messaging.system": "rabbitmq",
                    "messaging.operation.type": "publish",
                    "messaging.destination.name": m.topic,
                    "messaging.rabbitmq.destination.routing_key": m.clave,
                    "messaging.message.id": props.get("message_id", ""),
                    "messaging.message.conversation_id": props.get("correlation_id", ""),
                    "gastos.comando.tipo": m.tipo,
                },
            ),
        ):
            cabeceras = dict(props.get("headers", {}))
            propagate.inject(cabeceras)  # traceparent del span de publicación: el maquetador cuelga de él
            productor.publish(
                json.dumps(m.valor, separators=(",", ":")).encode(),
                exchange=m.topic,
                routing_key=m.clave,
                content_type="application/json",
                content_encoding="utf-8",
                delivery_mode=2,
                mandatory=True,
                headers=cabeceras,
                type=m.tipo,
                user_id=self.usuario,
                retry=False,  # el reintento es del relay (espera creciente) y del outbox (nada se marca sin confirmar)
                confirm_timeout=self.timeout,
                # 🔎 En AMQP, `expiration` son milisegundos en texto (así se guarda en el outbox); kombu la pide en
                # SEGUNDOS y la multiplica por 1000: pasarle el texto lo repetiría mil veces
                expiration=int(props["expiration"]) / 1000 if "expiration" in props else None,
                **{k: props[k] for k in PROPIEDADES if k in props},
            )
