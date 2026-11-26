"""Las respuestas del maquetador (módulo 122): `manage.py escuchar_respuestas_maquetador`. Corre hasta SIGTERM.

Con el usuario gastos-respuestas (RABBITMQ_RESPUESTAS_USUARIO/CONTRASENA: en producción, solo en su contenedor,
.env.respuestas): solo puede leer gastos.informes.respuestas. Se pueden arrancar varios (competing consumers): el inbox
(el estado del informe, con su hogar bloqueado) impide que una respuesta se procese dos veces.
"""

import logging
import signal

from django.conf import settings
from django.core.management.base import BaseCommand

from core.infrastructure.rabbitmq.conexion import conexion
from informes.infrastructure import container
from informes.infrastructure.consumidores.respuestas_del_maquetador import ConsumidorDeRespuestas, registrar_metrica

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Procesa las respuestas del maquetador de la cola gastos.informes.respuestas. Corre hasta recibir SIGTERM."

    def add_arguments(self, parser):
        parser.add_argument("--prefetch", type=int, default=10, help="Mensajes sin ack a la vez (como mucho)")

    def handle(self, *args, prefetch, **opciones):
        usuario, contrasena = settings.RABBITMQ["respuestas"]
        rabbitmq = conexion(
            usuario, contrasena, variables="RABBITMQ_RESPUESTAS_USUARIO y RABBITMQ_RESPUESTAS_CONTRASENA"
        )
        consumidor = ConsumidorDeRespuestas(rabbitmq, recibir=container.recibir_maquetacion, prefetch=prefetch)
        registrar_metrica(consumidor)
        for senal in (signal.SIGTERM, signal.SIGINT):  # docker stop: terminar el mensaje en curso y salir
            signal.signal(senal, lambda *_: consumidor.detener())
        logger.info("Escuchando gastos.informes.respuestas como %s (prefetch %s)", usuario, prefetch)
        consumidor.escuchar()
        rabbitmq.release()
        self.stdout.write("Respuestas: detenido")
