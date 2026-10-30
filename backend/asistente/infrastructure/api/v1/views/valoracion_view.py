# asistente/infrastructure/api/v1/views/valoracion_view.py — 👍 o 👎 a una respuesta del asistente (módulo 103)
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from asistente.application.quitar_valoracion_use_case.dtos.quitar_valoracion_input_dto import QuitarValoracionInputDTO
from asistente.application.valorar_respuesta_use_case.dtos.valorar_respuesta_input_dto import ValorarRespuestaInputDTO
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from asistente.infrastructure import container
from asistente.infrastructure.api.v1.serializers.valoracion_serializer import ValoracionSerializer
from hogares.infrastructure.api.base.hogar_desde_url_mixin import HogarDesdeUrlMixin
from hogares.infrastructure.api.base.rol_en_hogar import RolEnHogar
from hogares.models import Membresia


class ValoracionView(HogarDesdeUrlMixin, APIView):
    """La valoración de quien pide sobre una respuesta de SU conversación. PUT y DELETE: los dos son idempotentes (un
    doble clic o un reintento de red dejan lo mismo), así que no hace falta una Idempotency-Key."""

    permission_classes = [IsAuthenticated, RolEnHogar]
    roles_por_metodo = {m: Membresia.Rol.LECTOR for m in ("PUT", "DELETE")}  # son de cada persona: su rol no limita
    serializer_class = ValoracionSerializer

    @extend_schema(request=ValoracionSerializer, responses=ValoracionSerializer)
    def put(self, request, *args, conversacion_pk: int, mensaje_pk: int, **kwargs):
        datos = ValoracionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        entrada = ValorarRespuestaInputDTO(
            self.hogar.pk,
            self.actor,
            conversacion_pk,
            mensaje_pk,
            ValorDeValoracion(datos.validated_data["valor"]),
            datos.validated_data["comentario"],
        )
        return Response(ValoracionSerializer(container.valorar_respuesta().ejecutar(entrada)).data)

    @extend_schema(responses={204: None})
    def delete(self, request, *args, conversacion_pk: int, mensaje_pk: int, **kwargs):
        entrada = QuitarValoracionInputDTO(self.hogar.pk, self.actor, conversacion_pk, mensaje_pk)
        container.quitar_valoracion().ejecutar(entrada)
        return Response(status=status.HTTP_204_NO_CONTENT)
