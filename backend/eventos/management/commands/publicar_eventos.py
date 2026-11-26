"""El relay del outbox como proceso (módulos 85 y 122): `manage.py publicar_eventos`. UNO por despliegue.

Publica los eventos en Kafka y, desde el módulo 122, los comandos en RabbitMQ: un proceso, dos brokers, cada uno con
su usuario (KAFKA_USUARIO, RABBITMQ_COMANDOS_USUARIO). Cada destino tiene su lote y su espera: si RabbitMQ está caído,
los eventos siguen saliendo hacia Kafka (y al revés).
"""

import logging
import signal
import threading
import time
from dataclasses import dataclass, field

from confluent_kafka import KafkaException
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections
from opentelemetry.instrumentation.utils import suppress_instrumentation

from core.infrastructure.rabbitmq.conexion import conexion
from eventos.domain.exceptions.publicacion_no_confirmada_exception import PublicacionNoConfirmadaException
from eventos.infrastructure.messaging.kafka import productor
from eventos.infrastructure.relay.publicar_lote import publicar_comandos, publicar_lote

logger = logging.getLogger(__name__)


@dataclass
class _Destino:
    nombre: str
    publicar: object  # (tamano) -> int
    espera: float = 1.0  # tras un error, cada vez más (máximo 30 s)
    siguiente: float = 0.0  # cuándo se puede volver a intentar (time.monotonic)
    total: int = field(default=0)


class Command(BaseCommand):
    help = "Publica los eventos del outbox en Kafka y los comandos en RabbitMQ. Corre hasta recibir SIGTERM."

    def add_arguments(self, parser):
        parser.add_argument("--intervalo", type=float, default=0.5, help="Segundos de espera si no hay nada")
        parser.add_argument("--lote", type=int, default=500)
        parser.add_argument("--una-vez", action="store_true", help="Publica lo pendiente y termina")

    def handle(self, *args, intervalo, lote, una_vez, **opciones):
        parar = threading.Event()
        for senal in (signal.SIGTERM, signal.SIGINT):  # docker stop manda SIGTERM: terminar el lote y salir
            signal.signal(senal, lambda *_: parar.set())

        kafka = productor()
        usuario, contrasena = settings.RABBITMQ["comandos"]
        rabbitmq = conexion(usuario, contrasena, variables="RABBITMQ_COMANDOS_USUARIO y RABBITMQ_COMANDOS_CONTRASENA")
        destinos = [
            _Destino("kafka", lambda n: publicar_lote(kafka, tamano=n)),
            _Destino("rabbitmq", lambda n: publicar_comandos(rabbitmq, usuario=usuario, tamano=n)),
        ]
        while not parar.is_set():
            with suppress_instrumentation():  # su "SELECT 1" (CONN_HEALTH_CHECKS), cada 0,5 s, tampoco a Tempo
                close_old_connections()  # proceso de larga vida: si PostgreSQL se reinició, reconecta
            lleno = False
            for d in destinos:
                if time.monotonic() < d.siguiente:
                    continue
                try:
                    n = d.publicar(lote)
                except (PublicacionNoConfirmadaException, KafkaException, DatabaseError) as e:
                    # Ese broker (o PostgreSQL) caído: nada se ha marcado. Ese destino espera cada vez más; el otro sigue
                    logger.warning("No se pudo publicar el lote de %s (%s); reintento en %.0f s", d.nombre, e, d.espera)
                    d.siguiente, d.espera = time.monotonic() + d.espera, min(d.espera * 2, 30)
                    continue
                d.espera = 1.0
                d.total += n
                lleno |= n == lote
                if n:
                    logger.info("Publicados %s mensajes en %s", n, d.nombre)
            if una_vez and not lleno:
                break
            if not lleno:  # ningún lote lleno: no queda nada; si alguno lo estaba, seguir sin esperar
                parar.wait(intervalo)

        kafka.flush(10)
        rabbitmq.release()
        resumen = ", ".join(f"{d.total} en {d.nombre}" for d in destinos)
        self.stdout.write(f"Relay detenido ({resumen})")
