# asistente/infrastructure/api/v1/serializers/valoracion_serializer.py (módulo 103)
from rest_framework import serializers

from asistente.domain.bo.valoracion import MAX_COMENTARIO
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion

VALORES = [(v.value, v.value) for v in ValorDeValoracion]  # 👍/👎: el mismo tipo en el esquema (ENUM_NAME_OVERRIDES)


class ValoracionSerializer(serializers.Serializer):
    valor = serializers.ChoiceField(choices=VALORES)
    comentario = serializers.CharField(
        max_length=MAX_COMENTARIO, required=False, allow_blank=True, default="", help_text="Qué ha fallado (opcional)"
    )
