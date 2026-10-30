# asistente/infrastructure/api/v1/views/documento_viewset.py — los documentos del hogar (módulo 100b)
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from asistente.application.borrar_documento_use_case.dtos.borrar_documento_input_dto import BorrarDocumentoInputDTO
from asistente.application.cambiar_documento_use_case.dtos.cambiar_documento_input_dto import (
    CambiarDocumentoInputDTO,
)
from asistente.application.listar_documentos_use_case.dtos.listar_documentos_input_dto import (
    ListarDocumentosInputDTO,
)
from asistente.application.obtener_documento_use_case.dtos.obtener_documento_input_dto import (
    ObtenerDocumentoInputDTO,
)
from asistente.application.subir_documento_use_case.dtos.subir_documento_input_dto import SubirDocumentoInputDTO
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.infrastructure import container
from asistente.infrastructure.api.v1.serializers.documento_serializer import (
    CambiarDocumentoSerializer,
    DocumentoSerializer,
    SubirDocumentoSerializer,
    UrlDocumentoSerializer,
)
from core.infrastructure.api.views import consultas
from hogares.infrastructure.api.base.hogar_desde_url_mixin import HogarDesdeUrlMixin
from hogares.infrastructure.api.base.rol_en_hogar import RolEnHogar


class DocumentoViewSet(HogarDesdeUrlMixin, viewsets.ViewSet):
    """Contratos, facturas y garantías del hogar, para preguntarle al asistente. Los privados solo los ve (en la lista,
    en el detalle y en las búsquedas del asistente) quien los subió: para los demás, 404, como si no existieran.
    Subir responde 202: el texto se extrae (con OCR si hace falta) y se indexa en el worker."""

    permission_classes = [IsAuthenticated, RolEnHogar]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    lookup_field, lookup_url_kwarg, lookup_value_regex = "pk", None, r"\d+"
    serializer_class = DocumentoSerializer
    throttle_scope = None

    def get_throttles(self):
        self.throttle_scope = "subidas" if self.action == "create" else None  # extraer y embeber cuesta CPU
        return super().get_throttles()

    @extend_schema(responses=DocumentoSerializer(many=True))
    def list(self, request, *args, **kwargs):
        documentos = container.listar_documentos().ejecutar(ListarDocumentosInputDTO(self.hogar.pk, self.actor))
        return Response(DocumentoSerializer(documentos, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        leido = container.obtener_documento().ejecutar(
            ObtenerDocumentoInputDTO(self.hogar.pk, self.actor, consultas.id_de_la_url(self))
        )
        return Response(DocumentoSerializer(leido.documento).data)

    @extend_schema(request=SubirDocumentoSerializer, responses={202: DocumentoSerializer, 200: DocumentoSerializer})
    def create(self, request, *args, **kwargs):
        entrada = SubirDocumentoSerializer(data=request.data, context={})
        entrada.is_valid(raise_exception=True)
        datos, ctx = entrada.validated_data, entrada.context
        r = container.subir_documento().ejecutar(
            SubirDocumentoInputDTO(
                hogar_id=self.hogar.pk,
                actor=self.actor,
                nombre=datos.get("nombre") or datos["archivo"].name,
                tipo_mime=ctx["tipo_mime"],
                contenido=ctx["contenido"],
                tipo=TipoDeDocumento(datos["tipo"]),
                visibilidad=VisibilidadDeDocumento(datos["visibilidad"]),
            )
        )
        # el mismo archivo otra vez: 200 con el que ya había (no se sube ni se indexa dos veces)
        codigo = status.HTTP_200_OK if r.repetido else status.HTTP_202_ACCEPTED
        return Response(DocumentoSerializer(r.documento).data, status=codigo)

    @extend_schema(request=CambiarDocumentoSerializer, responses=DocumentoSerializer)
    def partial_update(self, request, *args, **kwargs):
        entrada = CambiarDocumentoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        cambiado = container.cambiar_documento().ejecutar(
            CambiarDocumentoInputDTO(
                self.hogar.pk,
                self.actor,
                consultas.id_de_la_url(self),
                nombre=d.get("nombre"),
                tipo=TipoDeDocumento(d["tipo"]) if "tipo" in d else None,
                visibilidad=VisibilidadDeDocumento(d["visibilidad"]) if "visibilidad" in d else None,
            )
        )
        return Response(DocumentoSerializer(cambiado).data)

    def destroy(self, request, *args, **kwargs):
        container.borrar_documento().ejecutar(
            BorrarDocumentoInputDTO(self.hogar.pk, self.actor, consultas.id_de_la_url(self))
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses=UrlDocumentoSerializer)
    @action(detail=True, methods=["get"])
    def archivo(self, request, *args, **kwargs):
        """URL temporal del archivo: adonde lleva una cita [D12·p3] del chat."""
        leido = container.obtener_documento().ejecutar(
            ObtenerDocumentoInputDTO(self.hogar.pk, self.actor, consultas.id_de_la_url(self))
        )
        return Response({"url": request.build_absolute_uri(leido.url)})
