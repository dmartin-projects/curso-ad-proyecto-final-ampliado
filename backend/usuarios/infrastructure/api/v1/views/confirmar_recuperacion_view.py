# usuarios/infrastructure/api/v1/views/confirmar_recuperacion_view.py — adapter de entrada HTTP de las cuentas (módulos 35 y 88)
from rest_framework.response import Response

from usuarios.application.confirmar_recuperacion_use_case.dtos.confirmar_recuperacion_input_dto import (
    ConfirmarRecuperacionInputDTO,
)
from usuarios.infrastructure import container
from usuarios.infrastructure.api.v1.serializers.enlace_serializer import EnlaceSerializer
from usuarios.infrastructure.api.v1.views.vista_publica_auth import VistaPublicaAuth


class ConfirmarRecuperacionView(VistaPublicaAuth):  # base del módulo 35, §4: pública, y responde 401 (no 403)
    throttle_scope = "enlace"  # puerta pública: el límite es por IP (DEFAULT_THROTTLE_RATES)

    def post(self, request, **kwargs):
        # Por un serializer: tipos y longitudes comprobados (un 400), nunca request.data.get (un 500 con {"uid": 5})
        datos = EnlaceSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        entrada = ConfirmarRecuperacionInputDTO(**datos.validated_data)
        container.confirmar_recuperacion().ejecutar(entrada)
        return Response(status=204)
