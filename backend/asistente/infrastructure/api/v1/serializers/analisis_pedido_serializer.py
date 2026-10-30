# asistente/infrastructure/api/v1/serializers/analisis_pedido_serializer.py (módulo 105)
from rest_framework import serializers


class AnalisisPedidoSerializer(serializers.Serializer):
    tarea = serializers.UUIDField()
    mes = serializers.CharField()
