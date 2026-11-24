# usuarios/infrastructure/api/v1/views/completar_registro_view.py — adapter de entrada HTTP de las cuentas (módulos 35 y 88)
from rest_framework.response import Response

from usuarios.application.completar_registro_use_case.dtos.completar_registro_input_dto import CompletarRegistroInputDTO
from usuarios.infrastructure import container
from usuarios.infrastructure.api.v1.serializers.enlace_serializer import EnlaceSerializer
from usuarios.infrastructure.api.v1.views.vista_publica_auth import VistaPublicaAuth


class CompletarRegistroView(VistaPublicaAuth):  # base del módulo 35, §4: pública, y responde 401 (no 403)
    throttle_scope = "enlace"  # puerta pública: el límite es por IP (DEFAULT_THROTTLE_RATES)

    def post(self, request, **kwargs):
        # Por un serializer: tipos y longitudes comprobados (un 400), nunca request.data.get (un 500 con {"uid": 5})
        datos = EnlaceSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        entrada = CompletarRegistroInputDTO(**datos.validated_data)
        container.completar_registro().ejecutar(entrada)
        return Response(status=204)
