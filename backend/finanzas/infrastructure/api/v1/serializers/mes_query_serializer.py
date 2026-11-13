# finanzas/infrastructure/api/v1/serializers/mes_query_serializer.py (módulos 73, 77 y 87)
from django.utils import timezone
from rest_framework import serializers


class MesQuerySerializer(serializers.Serializer):
    mes = serializers.DateField(input_formats=["%Y-%m"], required=False, help_text="AAAA-MM (por defecto, el actual)")

    def validate_mes(self, mes):
        # Un año razonable: la evolución del dashboard (77) retrocede 11 meses y ?mes=0001-05 llegaría al año 0
        if not 2000 <= mes.year <= timezone.localdate().year + 1:
            raise serializers.ValidationError("Un mes entre 2000 y el año que viene.")
        return mes
