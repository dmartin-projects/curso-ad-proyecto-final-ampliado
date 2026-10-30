# asistente/infrastructure/database/models/valoracion_model.py — 👍 o 👎 de una persona a una respuesta (módulo 103)
from django.conf import settings
from django.db import models

from asistente.infrastructure.database.models.mensaje_model import Mensaje
from hogares.models import Hogar


class Valoracion(models.Model):
    """Va con su respuesta: si se borra la conversación (la persona, o la retención del módulo 107), se borra
    (CASCADE). Una valoración no es contabilidad, como el consumo: es una opinión sobre algo que ya no existe."""

    class Valor(models.TextChoices):
        BIEN = "bien"
        MAL = "mal"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente"
        CASO = "caso"
        DESCARTADA = "descartada"

    mensaje = models.ForeignKey(Mensaje, on_delete=models.CASCADE, related_name="+")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    hogar = models.ForeignKey(Hogar, on_delete=models.CASCADE, related_name="+")
    valor = models.CharField(max_length=10, choices=Valor)
    comentario = models.CharField(max_length=500, blank=True)
    prompt = models.CharField(max_length=20, blank=True)  # la versión del prompt que escribió la respuesta
    estado = models.CharField(max_length=12, choices=Estado, default=Estado.PENDIENTE)
    creada = models.DateTimeField()

    class Meta:
        constraints = [
            # una por persona y respuesta: valorar otra vez la cambia (y dos PUT a la vez no crean dos)
            models.UniqueConstraint(fields=["mensaje", "usuario"], name="asistente_valoracion_una_por_persona"),
        ]
        indexes = [
            models.Index(fields=["creada"], name="asistente_valoracion_creada"),  # por versión, en los últimos días
            # la cola de revisión: solo los 👎 pendientes (un índice parcial, pequeño aunque haya miles de 👍)
            models.Index(
                fields=["creada"],
                name="asistente_valoracion_cola",
                condition=models.Q(valor="mal", estado="pendiente"),
            ),
        ]

    def __str__(self):
        return f"{self.valor}: {self.comentario[:40]}"
