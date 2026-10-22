# usuarios/infrastructure/api/v1/views/cambiar_password_view.py — adapter de entrada HTTP de las cuentas (módulos 35 y 88)
from rest_framework import generics

from usuarios.application.cambiar_contrasena_use_case.dtos.cambiar_contrasena_input_dto import CambiarContrasenaInputDTO
from usuarios.infrastructure import container
from usuarios.infrastructure.api.v1.serializers.cambiar_password_serializer import CambiarPasswordSerializer
from usuarios.infrastructure.api.v1.views.tokens_nuevos import con_tokens_nuevos


class CambiarPasswordView(generics.GenericAPIView):
    serializer_class = CambiarPasswordSerializer

    def post(self, request, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        entrada = CambiarContrasenaInputDTO(request.user.pk, s.validated_data["actual"], s.validated_data["nueva"])
        container.cambiar_contrasena().ejecutar(entrada)  # y cierra todas las sesiones
        return con_tokens_nuevos(request.user)  # menos esta: un par nuevo
