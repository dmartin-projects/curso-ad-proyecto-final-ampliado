# core/infrastructure/database/models/clave_idempotencia_model.py — Idempotency-Key ya vistas (módulos 39 y 88)
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models.functions import Now


class ClaveIdempotencia(models.Model):
    """Una Idempotency-Key ya vista y lo que respondimos (core/infrastructure/api/idempotencia.py)."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    clave = models.CharField(max_length=255)
    huella = models.CharField(max_length=64)  # sha256 del método, la ruta y el cuerpo
    completada = models.BooleanField(default=False)  # False: la primera aún se está ejecutando
    status = models.PositiveSmallIntegerField(null=True)
    cuerpo = models.JSONField(null=True, encoder=DjangoJSONEncoder)  # Decimal y fechas, como texto
    creada = models.DateTimeField(db_default=Now())

    class Meta:
        constraints = [models.UniqueConstraint(fields=["usuario", "clave"], name="clave_idempotencia_unica")]
        indexes = [models.Index(fields=["creada"], name="clave_idempotencia_creada")]  # la purga busca por fecha

    def __str__(self):
        return self.clave
