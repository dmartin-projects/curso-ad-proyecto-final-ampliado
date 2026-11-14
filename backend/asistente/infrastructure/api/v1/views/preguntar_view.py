# asistente/infrastructure/api/v1/views/preguntar_view.py — una pregunta, con la respuesta en streaming (módulo 97)
"""POST /api/v1/hogares/{h}/asistente/conversaciones/{c}/preguntar/  (JSON o multipart: texto [+ archivo])
→ 200 text/event-stream: inicio, tool, texto, grafico, archivo, propuesta, titulo, fin | error

- SSE y no WebSocket: es una respuesta HTTP normal que llega por partes y en un solo sentido. Pasa por Vercel y Caddy
  como el resto de la API, se autentica igual (el JWT del interceptor de Angular) y no necesita Channels.
- La vista es de DRF (síncrona): autentica, comprueba el rol, valida y responde 400/404 ANTES de empezar, porque una vez
  enviado el 200 ya no se puede cambiar el código. Lo que devuelve es una StreamingHttpResponse con un generador
  asíncrono, que Django sirve desde el bucle de ASGI.
- Una pregunta a la vez por conversación (409 si ya hay otra respondiéndose): el orden del historial es el que vio
  la persona.
"""

import uuid

from django.core.cache import cache
from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from asistente.application.chat.adjunto import MAX_BYTES, Adjunto, tipo_por_contenido
from asistente.application.consultar_cuota_use_case.dtos.consultar_cuota_input_dto import ConsultarCuotaInputDTO
from asistente.application.obtener_conversacion_use_case.dtos.obtener_conversacion_input_dto import (
    ObtenerConversacionInputDTO,
)
from asistente.application.obtener_estado_use_case.dtos.obtener_estado_input_dto import ObtenerEstadoInputDTO
from asistente.application.responder_pregunta_use_case.dtos.responder_pregunta_input_dto import (
    ResponderPreguntaInputDTO,
)
from asistente.domain.exceptions.adjunto_no_valido_exception import AdjuntoNoValidoException
from asistente.domain.exceptions.asistente_no_disponible_exception import AsistenteNoDisponibleException
from asistente.domain.exceptions.conversacion_ocupada_exception import ConversacionOcupadaException
from asistente.domain.exceptions.cuota_agotada_exception import CuotaAgotadaException
from asistente.infrastructure import container
from asistente.infrastructure.api.v1.serializers.pregunta_serializer import PreguntaSerializer
from asistente.infrastructure.api.v1.streaming.transmitir import transmitir
from asistente.infrastructure.api.v1.views.sin_negociacion import SinNegociacion
from asistente.infrastructure.database.models.conversacion_model import Conversacion as ConversacionModel
from asistente.infrastructure.telemetria import instrumentos
from core.infrastructure.api.views import consultas
from hogares.infrastructure.api.base.hogar_desde_url_mixin import HogarDesdeUrlMixin
from hogares.infrastructure.api.base.rol_en_hogar import RolEnHogar
from hogares.models import Membresia

# Una pregunta a la vez por conversación: con dos (dos pestañas), el historial quedaría pregunta A, pregunta B, turnos
# de A, turnos de B, y cada respuesta se generaría sin ver la otra pregunta. Caduca sola si el proceso muere a mitad
RESPONDIENDO = 300  # segundos: más de lo que dura cualquier respuesta (los límites del agente, módulo 94)

AGOTADA = {
    "persona": "Has llegado al límite de preguntas de hoy. Mañana vuelves a tenerlo.",
    "hogar": "El hogar ha llegado al límite del asistente de este mes.",
}


class PreguntarView(HogarDesdeUrlMixin, APIView):
    """Una pregunta en una conversación. La respuesta, en streaming (Server-Sent Events): inicio, tool, texto,
    grafico, archivo, propuesta, titulo y fin (o error)."""

    permission_classes = [IsAuthenticated, RolEnHogar]
    roles_por_metodo = {"POST": Membresia.Rol.LECTOR}  # el agente solo lee; cambiar algo lo decide quien confirma
    parser_classes = [JSONParser, MultiPartParser]
    content_negotiation_class = SinNegociacion
    # Dos frenos distintos: el throttle (20 por minuto) para las ráfagas (un doble clic, un script); la cuota del plan
    # (módulo 98) para el gasto del día y del mes
    throttle_scope = "asistente"

    @extend_schema(
        request={"application/json": PreguntaSerializer, "multipart/form-data": PreguntaSerializer},
        responses={(200, "text/event-stream"): OpenApiResponse(description="Los pasos de la respuesta (SSE)")},
    )
    def post(self, request, hogar_pk: int, pk: int, **kwargs):
        datos = PreguntaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        hogar_id, actor = self.hogar.pk, self.actor
        # Módulo 107: apagado, o sin ningún modelo disponible: un 503 ahora, no una pregunta que falla a los 30 s
        if not (estado := container.obtener_estado().ejecutar(ObtenerEstadoInputDTO(hogar_id, actor))).activo:
            raise AsistenteNoDisponibleException(estado.motivo)
        # La conversación, de quien pregunta: el 404, ahora (después del 200 ya no se puede)
        if container.obtener_conversacion().ejecutar(ObtenerConversacionInputDTO(hogar_id, actor, pk)) is None:
            raise consultas.no_encontrado(ConversacionModel)
        # Módulo 98: la cuota, también ahora (un 429 con Retry-After). El use case la vuelve a mirar al empezar
        cuota = container.consultar_cuota().ejecutar(ConsultarCuotaInputDTO(hogar_id, actor))
        if cuota.agotada:
            instrumentos.cuota_agotada.add(
                1, {"gastos.asistente.plan": cuota.plan, "gastos.asistente.cuota": cuota.agotada_por}
            )
            segundos = max(1, int((cuota.renueva - timezone.now()).total_seconds()))
            raise CuotaAgotadaException(
                AGOTADA[cuota.agotada_por], segundos=segundos, renueva=cuota.renueva.isoformat()
            )
        adjunto = self._adjunto(datos.validated_data.get("archivo"))
        texto = datos.validated_data["texto"]
        # El último 4xx posible: se coge después de validar, para no dejarla cogida por una pregunta que no empieza
        ocupada, turno = f"asistente:respondiendo:{pk}", uuid.uuid4().hex
        if not cache.add(ocupada, turno, timeout=RESPONDIENDO):  # atómico: de dos a la vez, una sola la coge
            raise ConversacionOcupadaException()

        def trabajo(emisor):
            try:
                entrada = ResponderPreguntaInputDTO(hogar_id, actor, pk, texto, emisor, adjunto)
                container.responder_pregunta().ejecutar(entrada)
            finally:
                if cache.get(ocupada) == turno:  # solo si sigue siendo suya (pudo caducar y cogerla otra)
                    cache.delete(ocupada)

        respuesta = StreamingHttpResponse(transmitir(trabajo), content_type="text/event-stream; charset=utf-8")
        respuesta["Cache-Control"] = "no-cache"  # ni el navegador ni un proxy deben guardarla ni agruparla
        respuesta["X-Accel-Buffering"] = "no"  # nginx (y los proxies que lo imitan): enviar cada trozo, no acumular
        return respuesta

    @staticmethod
    def _adjunto(archivo) -> Adjunto | None:
        if archivo is None:
            return None
        if archivo.size > MAX_BYTES:
            raise ValidationError({"archivo": [AdjuntoNoValidoException.mensaje]})
        contenido = archivo.read()
        if (tipo := tipo_por_contenido(contenido)) is None:  # el contenido, no el Content-Type del cliente
            raise ValidationError({"archivo": [AdjuntoNoValidoException.mensaje]})
        return Adjunto(archivo.name, tipo, contenido)
