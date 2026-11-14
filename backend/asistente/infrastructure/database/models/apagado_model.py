# asistente/infrastructure/database/models/apagado_model.py — el apagado de emergencia (ejercicio 1 del 107)
from django.db import models


class Apagado(models.Model):
    """Una fila (pk=1) mientras el asistente está apagado con manage.py interruptor_asistente. En la base de datos y no
    en Redis: en producción Redis tiene `allkeys-lru` (con la memoria llena, borra la clave que menos se usa) y se puede
    vaciar o reiniciar; un apagado por un incidente de seguridad no puede deshacerse solo por eso."""

    desde = models.DateTimeField()
    hasta = models.DateTimeField(null=True, blank=True)  # None: hasta que alguien lo encienda (lo normal)
    motivo = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"Apagado desde {self.desde:%Y-%m-%d %H:%M}"
