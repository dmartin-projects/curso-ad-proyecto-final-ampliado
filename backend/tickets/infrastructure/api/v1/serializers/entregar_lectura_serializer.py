# tickets/infrastructure/api/v1/serializers/entregar_lectura_serializer.py (módulo 86b)
from rest_framework import serializers

from tickets.infrastructure.ia.datos_ticket_serializer import DatosTicketSerializer


class EntregarLecturaSerializer(serializers.Serializer):
    """Lo que devuelve la Lambda. Viene firmado, pero es una entrada externa más: los datos se validan con el mismo
    serializer que la respuesta de la IA (que es de donde salen)."""

    texto = serializers.CharField(max_length=20_000, allow_blank=True, trim_whitespace=False)
    datos = DatosTicketSerializer(required=False)
    ilegible = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    fallo = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if sum(map(bool, (attrs.get("datos"), attrs["ilegible"], attrs["fallo"]))) != 1:
            raise serializers.ValidationError("Una lectura lleva datos, o ilegible, o fallo: exactamente uno.")
        return attrs
