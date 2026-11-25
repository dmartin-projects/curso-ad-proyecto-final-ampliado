# tickets/infrastructure/api/v1/views/lectura_remota_views.py — la API de la Lambda de los tickets (módulo 86b)
"""Dos vistas, solo para la Lambda: sin sesión ni JWT, con la petición firmada (PeticionFirmada). La Lambda no tiene
permisos sobre la base de datos ni sobre S3: todo lo que necesita se lo da esta API, y lo que lee se lo devuelve."""

from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from core.infrastructure.api.permissions.peticion_firmada import PeticionFirmada
from oauth.infrastructure.api.authentication.autenticacion_oauth import AutenticacionOAuth
from oauth.infrastructure.api.permissions.es_servicio import EsServicio
from tickets.application.entregar_lectura_use_case.dtos.entregar_lectura_input_dto import EntregarLecturaInputDTO
from tickets.application.reclamar_para_leer_use_case.dtos.reclamar_para_leer_input_dto import ReclamarParaLeerInputDTO
from tickets.domain.exceptions.ticket_no_encontrado_exception import TicketNoEncontradoException
from tickets.infrastructure import container
from tickets.infrastructure.api.v1.serializers.entregar_lectura_serializer import EntregarLecturaSerializer
from tickets.infrastructure.ia.extractor_ia import a_datos


class TokenDeLaLambda(BasePermission):
    """Ejercicio 3 del 119: en vez de la firma, un token de client credentials (opaco, de la API) con `tickets:leer`.
    Lo pide la Lambda con private_key_jwt: el servidor guarda su clave pública, no un secreto compartido."""

    def has_permission(self, request, view):
        return EsServicio().has_permission(request, view) and request.auth.permite("tickets:leer")


class _DeLaLambda(APIView):
    # Ni sesión ni el JWT de la SPA (ni CSRF, que va con la sesión): la firma o (ejercicio 3 del 119) un token de
    # servicio de la API (AutenticacionOAuth: sin Authorization, no hace nada y decide la firma)
    authentication_classes = [AutenticacionOAuth]
    permission_classes = [PeticionFirmada | TokenDeLaLambda]

    def get_authenticate_header(self, request):
        # Sin Authorization (la Lambda con firma), un 403 como siempre; con un Bearer que no vale, el 401 del RFC 6750
        return super().get_authenticate_header(request) if request.headers.get("Authorization") else None

    secreto_ajuste = "TICKETS_LAMBDA_SECRETO"
    throttle_classes: list = []  # la limita maximum_concurrency del event source mapping (tickets.tf), no un usuario
    schema = None  # fuera del OpenAPI público


class ReclamarParaLeerView(_DeLaLambda):
    def post(self, request, ticket_id: int, **ruta):  # ruta: la versión de la URL (v1)
        ticket = container.reclamar_para_leer().ejecutar(ReclamarParaLeerInputDTO(ticket_id))
        if ticket is None:
            return Response(status=status.HTTP_204_NO_CONTENT)  # nada que hacer: la Lambda da el mensaje por bueno
        return Response(
            {
                "ticket_id": ticket.ticket_id,
                "tipo_archivo": ticket.tipo_archivo,
                "url_archivo": ticket.url_archivo,
                "texto": ticket.texto,
                "categorias": list(ticket.categorias),
            }
        )


class EntregarLecturaView(_DeLaLambda):
    def post(self, request, ticket_id: int, **ruta):  # ruta: la versión de la URL (v1)
        s = EntregarLecturaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        entrada = EntregarLecturaInputDTO(
            ticket_id,
            d["texto"],
            datos=a_datos(d["datos"]) if d.get("datos") else None,  # lo validado, como la respuesta de la IA
            ilegible=d["ilegible"],
            fallo=d["fallo"],
        )
        try:
            estado = container.entregar_lectura().ejecutar(entrada)
        except TicketNoEncontradoException:
            estado = None  # lo borraron mientras se leía: nada que entregar, y no es un error de la Lambda
        return Response({"estado": estado or "omitido"})
