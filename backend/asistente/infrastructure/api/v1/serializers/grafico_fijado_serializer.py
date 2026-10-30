# asistente/infrastructure/api/v1/serializers/grafico_fijado_serializer.py (módulo 97)
from rest_framework import serializers

from asistente.infrastructure.api.v1.serializers.especificacion_serializer import EspecificacionSerializer


class GraficoFijadoSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    especificacion = EspecificacionSerializer()
    fijado_por = serializers.CharField(read_only=True, allow_null=True)
    grafico = serializers.JSONField(read_only=True, allow_null=True, help_text="etiquetas y series, calculadas ahora")
    error = serializers.CharField(read_only=True, allow_null=True)
