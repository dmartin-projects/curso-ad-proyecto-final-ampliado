# informes/infrastructure/consumidores/respuestas_del_maquetador.py — adapter de entrada: las respuestas del maquetador
# por RabbitMQ (módulo 122)
#
# Lee la cola duradera gastos.informes.respuestas (el reply_to de los encargos) con el usuario gastos-respuestas, que
# solo puede leer esa cola (y medir su DLQ). Por cada mensaje:
# 1. ¿Quién lo publicó? El user_id lo comprobó RabbitMQ al publicarlo (tiene que ser el usuario de la conexión que lo
#    mandó): si no es `maquetador`, no es una respuesta, aunque lo parezca. A la DLQ.
# 2. ¿Se puede leer? Un tipo desconocido, un JSON roto o un trabajo que no es el del correlation_id: a la DLQ
#    (reject sin requeue: la política de la cola lo lleva a gastos.informes.respuestas.dlq). Reintentarlo daría lo mismo.
# 3. RecibirMaquetacionUseCase (el inbox: una respuesta repetida se descarta) y, después, el ack. Si el proceso muere
#    antes del ack, RabbitMQ la entrega otra vez: el use case la descarta o la procesa, nunca dos veces.
# Un error transitorio (la base de datos, el almacenamiento) se reintenta AQUÍ, con espera, sin devolver el mensaje a la
# cola: cada devolución cuenta para el delivery-limit de la quorum queue, y una caída larga de PostgreSQL mandaría
# respuestas buenas a la DLQ.
import logging
import threading
import time
from collections.abc import Callable

from django.db import DatabaseError
from kombu import Consumer, Queue
from opentelemetry import metrics
from opentelemetry.metrics import Observation

from informes.application.recibir_maquetacion_use_case.i_recibir_maquetacion_use_case import (
    IRecibirMaquetacionUseCase,
)
from informes.infrastructure.cola import mensajes
from informes.infrastructure.cola.nombres import COLA_RESPUESTAS, COLA_RESPUESTAS_DLQ, MAQUETADOR

logger = logging.getLogger(__name__)
medidor = metrics.get_meter("gastos.informes")
recibidas = medidor.create_counter(
    "gastos.informes.respuestas", unit="{mensaje}", description="Respuestas del maquetador, por resultado"
)
TRANSITORIOS = (DatabaseError, OSError)
MEDIR_CADA = 30.0  # s: la profundidad de la DLQ


class ConsumidorDeRespuestas:
    def __init__(
        self,
        conexion,
        *,
        recibir: Callable[[], IRecibirMaquetacionUseCase],
        prefetch: int = 10,
        emisor: str = MAQUETADOR,
        espera_maxima: float = 30.0,
    ):
        self.conexion, self.recibir, self.prefetch, self.emisor = conexion, recibir, prefetch, emisor
        self.espera_maxima = espera_maxima
        self.parar = threading.Event()
        self.en_dlq: int | None = None

    def procesar(self, mensaje) -> str:
        """Un mensaje, de principio a fin (ack o reject). Devuelve el resultado, para el log y la métrica."""
        props = mensaje.properties
        if props.get("user_id") != self.emisor:
            return self._a_la_dlq(mensaje, f"publicado por {props.get('user_id')!r}, no por {self.emisor!r}")
        try:
            respuesta = mensajes.respuesta(props.get("type"), mensaje.body, props.get("correlation_id"))
        except mensajes.MensajeNoValidoException as e:
            return self._a_la_dlq(mensaje, str(e))
        espera = 1.0
        while True:
            try:
                resultado = str(self.recibir().ejecutar(respuesta))
                break
            except TRANSITORIOS as e:
                if self.parar.is_set():
                    mensaje.requeue()  # al parar, vuelve a la cola: la procesará el siguiente
                    return "devuelta"
                logger.warning("Respuesta %s: %s; reintento en %.0f s", respuesta.trabajo_id, e, espera)
                self.parar.wait(espera)
                espera = min(espera * 2, self.espera_maxima)
        mensaje.ack()
        recibidas.add(1, {"resultado": resultado})
        return resultado

    def _a_la_dlq(self, mensaje, motivo: str) -> str:
        logger.error("Mensaje %s de %s a la DLQ: %s", mensaje.properties.get("message_id"), COLA_RESPUESTAS, motivo)
        mensaje.reject(requeue=False)
        recibidas.add(1, {"resultado": "dlq"})
        return "dlq"

    def escuchar(self) -> None:
        """Hasta que alguien llame a detener() (SIGTERM). Con prefetch: RabbitMQ no le manda más de `prefetch` sin ack."""
        canal = self.conexion.channel()
        cola = Queue(COLA_RESPUESTAS, channel=canal, no_declare=True)  # la topología es de las definiciones
        medida = 0.0
        with Consumer(
            canal, queues=[cola], on_message=self.procesar, prefetch_count=self.prefetch, accept=["application/json"]
        ):
            while not self.parar.is_set():
                if time.monotonic() - medida > MEDIR_CADA:
                    self.medir_dlq(canal)
                    medida = time.monotonic()
                try:
                    self.conexion.drain_events(timeout=1)
                except TimeoutError:
                    continue
        canal.close()

    def medir_dlq(self, canal) -> int:
        """Los mensajes que esperan en la DLQ de las respuestas (una declaración pasiva: no crea nada)."""
        self.en_dlq = canal.queue_declare(COLA_RESPUESTAS_DLQ, passive=True).message_count
        return self.en_dlq

    def detener(self) -> None:
        self.parar.set()

    def observar(self, _opciones):
        if self.en_dlq is not None:
            yield Observation(self.en_dlq, {"cola": COLA_RESPUESTAS_DLQ})


def registrar_metrica(consumidor: ConsumidorDeRespuestas) -> None:
    """gastos.mensajeria.mensajes{cola}: lo que espera en la DLQ. RabbitMQ no la exporta aquí (rabbitmq_prometheus va
    sin autenticación y no está activado): la mide cada servicio por su conexión. Alerta: más de 0 (reglas.yaml)."""
    medidor.create_observable_gauge(
        "gastos.mensajeria.mensajes",
        callbacks=[consumidor.observar],
        unit="{mensaje}",
        description="Mensajes en una cola de RabbitMQ (las DLQ)",
    )
