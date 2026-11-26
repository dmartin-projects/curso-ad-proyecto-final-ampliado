# eventos/infrastructure/database/models/evento_pendiente_model.py — la tabla del outbox (módulos 85, 88 y 122)
from django.db import models
from django.db.models import Q


class EventoPendiente(models.Model):
    """Outbox (módulo 85): un mensaje para Kafka, guardado en la MISMA transacción que el cambio que cuenta.

    Si la transacción se deshace, el evento desaparece con ella; si se confirma, el relay
    (`manage.py publicar_eventos`) lo publica en Kafka tarde o temprano, aunque Kafka esté caído ahora.
    El id hace de número de versión: es creciente y el relay publica en ese orden.

    Módulo 122: también los comandos para otros servicios (destino rabbitmq), con la misma garantía: el encargo sale si
    y solo si se guarda el cambio que lo pide. Entonces `topic` es el exchange, `clave` la routing key y `propiedades`
    las de AMQP (message_id, correlation_id, reply_to…).
    """

    destino = models.CharField(max_length=10, default="kafka")  # eventos.domain.enums.Destino
    topic = models.CharField(max_length=100)
    clave = models.CharField(max_length=100)  # misma clave → misma partición → mismo orden
    propiedades = models.JSONField(default=dict, blank=True)  # módulo 122: las de AMQP de un comando
    valor = models.JSONField(null=True)  # None = "tombstone": este objeto ya no existe
    tipo = models.CharField(max_length=50)  # movimiento.creado, movimiento.actualizado…
    traceparent = models.CharField(max_length=55, blank=True)  # la traza de quien hizo el cambio (módulo 84)
    creado = models.DateTimeField(auto_now_add=True)
    publicado = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "evento pendiente"
        verbose_name_plural = "eventos pendientes"
        indexes = [
            # El relay solo busca los no publicados, de un destino cada vez: índice parcial, pequeño aunque la tabla crezca
            models.Index(fields=["destino", "id"], condition=Q(publicado__isnull=True), name="evento_sin_publicar"),
            models.Index(fields=["publicado"], condition=Q(publicado__isnull=False), name="evento_publicado"),
        ]

    def __str__(self):
        return f"{self.tipo} {self.clave} (#{self.pk})"
