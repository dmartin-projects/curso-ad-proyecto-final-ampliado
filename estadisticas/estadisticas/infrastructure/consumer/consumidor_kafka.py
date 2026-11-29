# estadisticas/infrastructure/consumer/consumidor_kafka.py — el consumidor de Kafka (módulo 85): el adapter de
# ENTRADA que alimenta el use case ProcesarLoteUseCase (módulo 89)
#
# Un proceso aparte de la API: se escala por separado (hasta tantos consumidores como particiones) y si se cae, la
# API sigue respondiendo con los datos que ya tiene.
#
# Ciclo: leer un lote → el use case lo aplica en UNA transacción y la confirma → confirmar a Kafka el offset ("hasta
# aquí he procesado"). Si el proceso muere entre los dos commits, al volver relee ese lote: la proyección es
# idempotente, así que no pasa nada (al menos una vez + idempotencia).
#
# El bucle es síncrono, como confluent-kafka: consume() espera mensajes en este hilo, y el proceso no tiene nada más
# que hacer mientras tanto. El use case es asíncrono (el mismo para cualquier adapter de entrada): se ejecuta con
# bucle.run(), en UN event loop para todo el proceso (sqlalchemy_setup.bucle_con_base_de_datos).
#
# Lo que es de Kafka se queda aquí: crear el Consumer, convertir cada mensaje, confirmar offsets, rebobinar.
import logging
import signal
import threading
from contextlib import closing
from datetime import UTC, datetime

from confluent_kafka import Consumer, KafkaError, KafkaException, Message, TopicPartition

from estadisticas.ajustes import ajustes
from estadisticas.application.procesar_lote_use_case.dtos.procesar_lote_input_dto import ProcesarLoteInputDTO
from estadisticas.application.shared.dtos.mensaje_input_dto import MensajeInputDTO
from estadisticas.domain.exceptions.esquema_desconocido_exception import EsquemaDesconocidoException
from estadisticas.domain.services.interpretacion import ILEGIBLE
from estadisticas.infrastructure import container
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import bucle_con_base_de_datos
from estadisticas.infrastructure.kafka.conexion import config_kafka
from estadisticas.infrastructure.messaging.aparcados_kafka import comprobar_topic
from estadisticas.infrastructure.telemetry import telemetria
from estadisticas.infrastructure.telemetry.registro import configurar_logs

logger = logging.getLogger("estadisticas.consumidor")


def crear_consumidor() -> Consumer:
    a = ajustes()
    return Consumer(
        {
            **config_kafka(a),  # módulo 121: SASL_SSL con su usuario; sin credenciales, no arranca
            "group.id": a.kafka_grupo,
            # Sin offset guardado para el grupo (la primera vez, o tras reconstruir): desde el principio
            "auto.offset.reset": "earliest",
            # Los offsets los confirmamos NOSOTROS, después de guardar en PostgreSQL. Con el autocommit,
            # Kafka podría dar por leído un mensaje que todavía no está en la base de datos.
            "enable.auto.commit": False,
            # Reparto incremental: al entrar o salir un consumidor, solo se mueven las particiones necesarias
            "partition.assignment.strategy": "cooperative-sticky",
        }
    )


def _texto(valor: bytes | None) -> tuple[str, bool]:
    """Bytes de Kafka → texto, y si se ha podido leer. Sin lanzar: un mensaje que no se puede traducir aquí nunca
    llegaría al use case ni a la dead letter queue, y se repetiría sin fin (bloquearía su partición)."""
    if valor is None:
        return "", True
    try:
        return valor.decode(), True
    except UnicodeDecodeError:
        return valor.decode(errors="replace"), False


def a_mensaje(msg: Message) -> MensajeInputDTO:
    """De confluent_kafka.Message al InputDTO del use case. Una clave o una cabecera que no son UTF-8 se marcan
    (ILEGIBLE): interpretar() las trata como un mensaje mal formado y el use case lo aparca."""
    _tipo, marca_ms = msg.timestamp()
    clave, legible = _texto(msg.key())
    cabeceras = {}
    for k, v in msg.headers() or []:
        cabeceras[k], ok = _texto(v)
        legible = legible and ok
    if not legible:
        cabeceras[ILEGIBLE] = "1"
    return MensajeInputDTO(
        topic=msg.topic(),
        particion=msg.partition(),
        offset=msg.offset(),
        clave=clave,
        valor=msg.value(),
        marca=datetime.fromtimestamp(marca_ms / 1000, UTC),
        cabeceras=cabeceras,
    )


def _rebobinar(consumidor: Consumer, mensajes: list[Message]) -> None:
    """Tras un fallo, vuelve al primer mensaje del lote en cada partición: sin esto, el siguiente consume()
    seguiría DESPUÉS del lote fallido y esos mensajes se perderían hasta reiniciar el proceso."""
    primeros: dict[tuple[str, int], int] = {}
    for m in mensajes:
        if not m.error():
            clave = (m.topic(), m.partition())
            primeros[clave] = min(primeros.get(clave, m.offset()), m.offset())
    for (topic, particion), offset in primeros.items():
        consumidor.seek(TopicPartition(topic, particion, offset))


def ejecutar(parar: threading.Event, consumidor: Consumer | None = None) -> None:
    a = ajustes()
    consumidor = consumidor or crear_consumidor()
    comprobar_topic(consumidor, a.topic_dlq)  # sin él, un mensaje venenoso no tendría dónde ir
    procesar = container.procesar_lote()  # el use case, montado por el composition root
    consumidor.subscribe([a.topic_movimientos, a.topic_membresias, a.topic_sesiones])
    espera = 1.0
    # closing(): al salir, consumidor.close() avisa al grupo, y sus particiones pasan a otro sin esperar
    with bucle_con_base_de_datos() as bucle, closing(consumidor):
        while not parar.is_set():
            mensajes = consumidor.consume(num_messages=500, timeout=1.0)
            if not mensajes:
                continue
            for m in mensajes:
                if m.error() and m.error().code() != KafkaError._PARTITION_EOF:
                    logger.error("Error de Kafka: %s", m.error())
            validos = [m for m in mensajes if not m.error()]
            if not validos:  # solo errores (el broker no responde): nada que aplicar ni que confirmar
                continue
            try:
                n = bucle.run(procesar.ejecutar(ProcesarLoteInputDTO(mensajes=[a_mensaje(m) for m in validos])))
            except EsquemaDesconocidoException:
                # Un formato nuevo que este servicio no entiende: parar en vez de saltárselo en silencio.
                # Se actualiza el servicio y, al volver, sigue por aquí (el offset no se ha confirmado).
                logger.exception("Mensaje con un esquema desconocido: el consumidor se detiene")
                raise
            except Exception:  # PostgreSQL caído, un bug…: nada confirmado ni en la BD ni en Kafka
                logger.exception("No se pudo aplicar el lote; reintento en %.0f s", espera)
                _rebobinar(consumidor, mensajes)
                parar.wait(espera)
                espera = min(espera * 2, 30)
                continue
            espera = 1.0
            try:
                consumidor.commit(asynchronous=False)  # DESPUÉS de confirmar en PostgreSQL
            except KafkaException as e:
                # Un rebalance a mitad, el broker caído… El lote ya está en PostgreSQL: si alguien lo relee (este
                # consumidor tras reiniciar, u otro que recibe la partición), la proyección es idempotente. No
                # hay que parar: el siguiente commit confirma también estos offsets.
                logger.warning("No se pudo confirmar el offset en Kafka: %s", e)
            logger.info("Aplicados %s eventos", n)


def main() -> None:
    configurar_logs()  # módulo 124: texto o JSON (LOG_FORMAT), con el trace_id
    telemetria.configurar("estadisticas-consumidor")
    parar = threading.Event()
    for senal in (signal.SIGTERM, signal.SIGINT):
        signal.signal(senal, lambda *_: parar.set())
    ejecutar(parar)
