# asistente/infrastructure/database/models/documento_del_hogar_model.py — contratos, facturas y garantías (módulo 100b)
from django.conf import settings
from django.db import models

from hogares.models import Hogar


class DocumentoDelHogar(models.Model):
    hogar = models.ForeignKey(Hogar, on_delete=models.CASCADE, related_name="+")
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    nombre = models.CharField(max_length=200)
    tipo = models.CharField(max_length=20)
    formato = models.CharField(max_length=10)
    visibilidad = models.CharField(max_length=10)
    ruta = models.CharField(max_length=300)
    huella = models.CharField(max_length=64)  # sha256 del archivo
    tamano = models.PositiveIntegerField()
    estado = models.CharField(max_length=20)
    motivo = models.CharField(max_length=300, blank=True)
    paginas = models.PositiveIntegerField(default=0)
    creado = models.DateTimeField()

    class Meta:
        ordering = ["-creado", "-id"]
        indexes = [models.Index(fields=["hogar", "huella"], name="asistente_documento_huella")]

    def __str__(self):
        return self.nombre
