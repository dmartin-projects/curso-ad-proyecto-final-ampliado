# asistente/infrastructure/api/v1/views/cancelar_analisis_view.py — cancelar el análisis (módulo 105, ejercicio 1)
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from asistente.application.cancelar_analisis_use_case.dtos.cancelar_analisis_input_dto import CancelarAnalisisInputDTO
from asistente.infrastructure import container
from hogares.infrastructure.api.base.hogar_desde_url_mixin import HogarDesdeUrlMixin
from hogares.infrastructure.api.base.rol_en_hogar import RolEnHogar
from hogares.models import Membresia


class CancelarAnalisisView(HogarDesdeUrlMixin, APIView):
    """Ejercicio 1: pedir que pare. 202 también: el worker lo verá entre especialista y especialista."""

    permission_classes = [IsAuthenticated, RolEnHogar]
    roles_por_metodo = {"DELETE": Membresia.Rol.LECTOR}

    @extend_schema(responses={202: None})
    def delete(self, request, hogar_pk: int, tarea, **kwargs):
        container.cancelar_analisis().ejecutar(CancelarAnalisisInputDTO(self.hogar.pk, self.actor, str(tarea)))
        return Response(status=status.HTTP_202_ACCEPTED)
