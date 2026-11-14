# finanzas/infrastructure/api/v1/views/dashboard_view.py — adapter de entrada HTTP (módulos 23, 77, 87, 88 y 90)
from zoneinfo import ZoneInfo

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.domain.vo.mes import Mes
from finanzas.application.obtener_dashboard_use_case.dtos.obtener_dashboard_input_dto import ObtenerDashboardInputDTO
from finanzas.infrastructure import container
from finanzas.infrastructure.api.v1.serializers.dashboard_serializer import DashboardSerializer
from finanzas.infrastructure.api.v1.serializers.mes_query_serializer import MesQuerySerializer
from finanzas.infrastructure.cache import dashboard_cache
from hogares.infrastructure.api.base.hogar_desde_url_mixin import HogarDesdeUrlMixin
from hogares.infrastructure.api.base.rol_en_hogar import RolEnHogar
from oauth.domain.enums.scope import Scope
from oauth.infrastructure.api.views.acepta_oauth import AceptaOAuth


def mes_actual(hogar) -> Mes:
    """El mes "de hoy" en la zona horaria del hogar: a las 00:30 del día 1 en Madrid aún es el mes anterior en UTC."""
    return Mes.de(timezone.localdate(timezone=ZoneInfo(hogar.zona_horaria)))


class DashboardView(AceptaOAuth, HogarDesdeUrlMixin, APIView):
    """Resumen del mes. Cacheado por hogar y versión; responde 304 si el cliente ya tiene la versión actual."""

    permission_classes = [IsAuthenticated, RolEnHogar]  # GET → lector
    scopes_por_accion = {None: Scope.GASTOS_LEER}  # módulo 90 (un APIView no tiene acción)

    @extend_schema(parameters=[MesQuerySerializer], responses={200: DashboardSerializer, 304: None})
    def get(self, request, *args, **kwargs):
        consulta = MesQuerySerializer(data=request.query_params)
        consulta.is_valid(raise_exception=True)
        fecha = consulta.validated_data.get("mes")
        mes = Mes.de(fecha) if fecha else mes_actual(self.hogar)

        # ETag barato: no hace falta calcular nada para saber si el cliente ya lo tiene (módulo 23). Con FORMATO, como
        # la clave de la caché: tras un despliegue que cambia la forma, el navegador no recibe un 304 con la vieja
        # La caché, detrás del use case, la vuelve a leer: si se invalida entre las dos lecturas, el cuerpo es más nuevo
        # que el ETag y la siguiente visita lo pide entero (inofensivo; el módulo 77 la lee una vez y la pasa)
        v = dashboard_cache.version(self.hogar.pk)
        etag = f'"dashboard-f{dashboard_cache.FORMATO}-{self.hogar.pk}-v{v}-{mes}"'
        cabeceras = {"ETag": etag, "Cache-Control": "private, no-cache"}  # el navegador guarda, pero pregunta
        if etag in request.headers.get("If-None-Match", ""):
            return Response(status=status.HTTP_304_NOT_MODIFIED, headers=cabeceras)

        datos = container.obtener_dashboard().ejecutar(ObtenerDashboardInputDTO(self.hogar.pk, self.actor, mes))
        return Response(DashboardSerializer(datos).data, headers=cabeceras)
