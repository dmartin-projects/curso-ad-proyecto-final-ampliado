# asistente/infrastructure/api/v1/serializers/conversaciones_query_serializer.py (módulos 39 y 97)
from rest_framework import serializers


class ConversacionesQuerySerializer(serializers.Serializer):
    """Los query params del listado, validados como un body: ?carpeta=abc → 400, no un 500."""

    carpeta = serializers.IntegerField(required=False, min_value=1, help_text="Solo las de esa carpeta")
    q = serializers.CharField(
        required=False, allow_blank=True, help_text="En el título o en los mensajes, sin tildes ni mayúsculas"
    )

    def validate_q(self, valor):
        return valor[:100] or None  # ejercicio 2: CharField ya quita los espacios de los extremos
