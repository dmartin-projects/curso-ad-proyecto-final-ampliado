# usuarios/infrastructure/api/v1/serializers/enlace_serializer.py (módulos 35 y 88)
from rest_framework import serializers


class EnlaceSerializer(serializers.Serializer):
    """El enlace del email (uid y token) y la contraseña nueva. Vacíos valen (el enlace no será válido: 400
    enlace_no_valido); lo que no sea texto, no: con request.data.get, un número o una lista llegaban tal cual al use
    case (urlsafe_base64_decode(5), check_token(u, 5), validate_password(123)) y eran un 500 sin autenticación."""

    uid = serializers.CharField(max_length=64, allow_blank=True, default="")
    token = serializers.CharField(max_length=128, allow_blank=True, default="")
    password = serializers.CharField(max_length=256, allow_blank=True, default="", trim_whitespace=False)


class EmailSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254, allow_blank=True, default="")  # sin EmailField: la misma respuesta
