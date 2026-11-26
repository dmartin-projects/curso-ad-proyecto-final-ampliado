# informes/infrastructure/api/v1/views/informe_viewset.py — adapter de entrada HTTP (módulos 78, 88, 118 y 123)
import io

from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from core.domain.vo.mes import Mes
from hogares.infrastructure.api.base.del_hogar_viewset import DelHogarViewSet
from informes.application.listar_informes_use_case.dtos.listar_informes_input_dto import ListarInformesInputDTO
from informes.application.obtener_informe_use_case.dtos.obtener_informe_input_dto import ObtenerInformeInputDTO
from informes.application.pedir_informe_use_case.dtos.pedir_informe_input_dto import PedirInformeInputDTO
from informes.application.ver_vista_previa_use_case.dtos.ver_vista_previa_input_dto import VerVistaPreviaInputDTO
from informes.infrastructure import container
from informes.infrastructure.api.v1.presenters.informe_presenter import presentar
from informes.infrastructure.api.v1.serializers.generar_informe_serializer import GenerarInformeSerializer
from informes.infrastructure.api.v1.serializers.informe_encolado_serializer import InformeEncoladoSerializer
from informes.infrastructure.api.v1.serializers.informe_serializer import InformeSerializer
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual as InformeMensualModel
from oauth.domain.enums.scope import Scope
from oauth.infrastructure.api.authentication.credencial_de_persona import credencial_de_persona
from oauth.infrastructure.api.views.acepta_oauth import AceptaOAuth


class InformeViewSet(AceptaOAuth, DelHogarViewSet):
    """Informes mensuales en PDF: /informes/ · /informes/2026-10/ · /informes/2026-10/pdf/"""

    modelo = InformeMensualModel
    serializer_class = InformeSerializer
    http_method_names = ["get", "post", "head", "options"]
    pagination_class = None
    lookup_field = "mes"
    lookup_value_regex = r"\d{4}-\d{2}"
    # Ejercicio 3 del 123: una aplicación (gastos-cli, con su gst_at_) puede ver la vista previa; su token se cambia
    # por uno para estadísticas en nombre de la persona (subject_token_type access_token). Lo demás, no se delega
    scopes_por_accion = {"vista_previa": Scope.GASTOS_LEER}

    def get_serializer_class(self):
        return GenerarInformeSerializer if self.action == "create" else InformeSerializer

    def get_throttles(self):
        # cada generación es un PDF de 1-2 s en el worker (y, con enviar, un email con adjunto a cada miembro); la
        # vista previa, uno al momento
        self.throttle_scope = {"create": "informes", "vista_previa": "vista_previa"}.get(self.action)
        return super().get_throttles()

    def _mes(self) -> Mes:
        """El mes de la URL (AAAA-MM), o 404."""
        anio, mes = map(int, self.kwargs["mes"].split("-"))
        try:
            return Mes(anio, mes)
        except ValueError as e:  # mes 13
            raise Http404 from e

    def _leer(self):
        """El informe del mes de la URL, o 404."""
        entrada = ObtenerInformeInputDTO(self.hogar.pk, self.actor, self._mes())
        informe = container.obtener_informe().ejecutar(entrada)
        if informe is None:
            raise Http404
        return informe

    def list(self, request, *args, **kwargs):
        informes = container.listar_informes().ejecutar(ListarInformesInputDTO(self.hogar.pk, self.actor))
        return Response(self.get_serializer([presentar(i) for i in informes], many=True).data)

    def retrieve(self, request, *args, **kwargs):
        return Response(self.get_serializer(presentar(self._leer())).data)

    @extend_schema(request=GenerarInformeSerializer, responses={202: InformeEncoladoSerializer})
    def create(self, request, *args, **kwargs):
        """Genera (o regenera) un informe bajo demanda, en segundo plano."""
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        pedido = PedirInformeInputDTO(self.hogar.pk, self.actor, **entrada.validated_data)
        mes = container.pedir_informe().ejecutar(pedido)
        # 202: aceptado, aún sin hacer. Location dice dónde estará el informe y Retry-After cuándo mirar (el PDF tarda
        # 1-2 s en el worker). Angular no mira: le avisa la notificación (módulo 76)
        ubicacion = self.reverse_action("detail", kwargs={"hogar_pk": self.hogar.pk, "mes": str(mes)})
        return Response(
            {"mes": str(mes), "estado": "generando"},
            status=status.HTTP_202_ACCEPTED,
            headers={"Location": ubicacion, "Retry-After": "2"},
        )

    @extend_schema(responses={(200, "application/pdf"): OpenApiResponse(description="El PDF")})
    @action(detail=True, methods=["get"])
    def pdf(self, request, *args, **kwargs):
        informe = self._leer()
        return FileResponse(  # se envía por trozos, sin cargar el PDF entero en memoria
            default_storage.open(informe.archivo, "rb"),
            as_attachment=True,  # Content-Disposition: attachment; filename="…" (lo lee Angular, módulo 51)
            filename=f"gastos-{self.hogar.nombre}-{informe.mes:%Y-%m}.pdf",
            content_type="application/pdf",
        )

    @extend_schema(
        responses={
            (200, "application/pdf"): OpenApiResponse(description="El PDF del mes, al momento (no se guarda)"),
            503: OpenApiResponse(description="El maquetador no puede ahora: Retry-After, o pedir el informe (202)"),
        }
    )
    @action(detail=True, methods=["get"], url_path="vista-previa")
    def vista_previa(self, request, *args, **kwargs):
        """El PDF del mes al momento, para verlo en el navegador: no se guarda ni se envía. Si ahora no se puede
        generar, 503 con Retry-After; pedir el informe (POST a la lista) sigue funcionando y avisa cuando está."""
        # Módulo 118: síncrono de punta a punta (con INFORMES_MAQUETADOR=grpc, un deadline de 6 s). El 503 lo pone
        # MaquetadorNoDisponibleException en el exception handler, como cualquier error de dominio.
        # Módulo 123: con la sección de estadísticas, pedida EN NOMBRE de la persona (su token, cambiado por uno para
        # estadísticas). El token se queda en esta petición: nunca va a una tarea ni a una cola
        persona = credencial_de_persona(request)
        caso = container.ver_vista_previa(persona)
        pdf = caso.ejecutar(VerVistaPreviaInputDTO(self.hogar.pk, self.actor, self._mes()))
        respuesta = FileResponse(  # inline: el navegador lo abre en vez de descargarlo; filename, bien escapado
            io.BytesIO(pdf),
            filename=f"gastos-{self.hogar.nombre}-{self.kwargs['mes']}.pdf",
            content_type="application/pdf",
        )
        respuesta["Cache-Control"] = "no-store"  # son los datos de ahora: el siguiente movimiento ya los cambia
        return respuesta
