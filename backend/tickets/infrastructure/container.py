# tickets/infrastructure/container.py — composition root de los tickets (módulo 88)
from django.conf import settings

from core.infrastructure.clock.reloj_django import RelojDjango
from core.infrastructure.database.auditoria_django import AuditoriaDjango
from core.infrastructure.database.unidad_de_trabajo_django import UnidadDeTrabajoDjango
from tickets.application.borrar_ticket_use_case.borrar_ticket_use_case import BorrarTicketUseCase
from tickets.application.borrar_ticket_use_case.i_borrar_ticket_use_case import IBorrarTicketUseCase
from tickets.application.confirmar_ticket_use_case.confirmar_ticket_use_case import ConfirmarTicketUseCase
from tickets.application.confirmar_ticket_use_case.i_confirmar_ticket_use_case import IConfirmarTicketUseCase
from tickets.application.contar_tickets_atascados_use_case.contar_tickets_atascados_use_case import (
    ContarTicketsAtascadosUseCase,
)
from tickets.application.contar_tickets_atascados_use_case.i_contar_tickets_atascados_use_case import (
    IContarTicketsAtascadosUseCase,
)
from tickets.application.desatascar_ticket_use_case.desatascar_ticket_use_case import DesatascarTicketUseCase
from tickets.application.desatascar_ticket_use_case.i_desatascar_ticket_use_case import IDesatascarTicketUseCase
from tickets.application.entregar_lectura_use_case.entregar_lectura_use_case import EntregarLecturaUseCase
from tickets.application.entregar_lectura_use_case.i_entregar_lectura_use_case import IEntregarLecturaUseCase
from tickets.application.leer_ticket_en_remoto_use_case.i_leer_ticket_en_remoto_use_case import (
    ILeerTicketEnRemotoUseCase,
)
from tickets.application.leer_ticket_en_remoto_use_case.leer_ticket_en_remoto_use_case import (
    LeerTicketEnRemotoUseCase,
)
from tickets.application.listar_tickets_use_case.i_listar_tickets_use_case import IListarTicketsUseCase
from tickets.application.listar_tickets_use_case.listar_tickets_use_case import ListarTicketsUseCase
from tickets.application.obtener_ticket_use_case.i_obtener_ticket_use_case import IObtenerTicketUseCase
from tickets.application.obtener_ticket_use_case.obtener_ticket_use_case import ObtenerTicketUseCase
from tickets.application.ports.i_api_de_tickets import IApiDeTickets
from tickets.application.ports.i_cola_de_tickets import IColaDeTickets
from tickets.application.ports.i_lector_de_tickets import ILectorDeTickets
from tickets.application.procesar_ticket_use_case.i_procesar_ticket_use_case import IProcesarTicketUseCase
from tickets.application.procesar_ticket_use_case.procesar_ticket_use_case import ProcesarTicketUseCase
from tickets.application.reclamar_para_leer_use_case.i_reclamar_para_leer_use_case import IReclamarParaLeerUseCase
from tickets.application.reclamar_para_leer_use_case.reclamar_para_leer_use_case import ReclamarParaLeerUseCase
from tickets.application.reprocesar_ticket_use_case.i_reprocesar_ticket_use_case import IReprocesarTicketUseCase
from tickets.application.reprocesar_ticket_use_case.reprocesar_ticket_use_case import ReprocesarTicketUseCase
from tickets.application.rescatar_tickets_atascados_use_case.i_rescatar_tickets_atascados_use_case import (
    IRescatarTicketsAtascadosUseCase,
)
from tickets.application.rescatar_tickets_atascados_use_case.rescatar_tickets_atascados_use_case import (
    RescatarTicketsAtascadosUseCase,
)
from tickets.application.subir_ticket_use_case.i_subir_ticket_use_case import ISubirTicketUseCase
from tickets.application.subir_ticket_use_case.subir_ticket_use_case import SubirTicketUseCase
from tickets.application.terminar_sin_gasto_use_case.i_terminar_sin_gasto_use_case import ITerminarSinGastoUseCase
from tickets.application.terminar_sin_gasto_use_case.terminar_sin_gasto_use_case import TerminarSinGastoUseCase
from tickets.infrastructure.database.repositories.ticket_command_repository_orm import TicketCommandRepositoryORM
from tickets.infrastructure.database.repositories.ticket_query_service_orm import TicketQueryServiceORM
from tickets.infrastructure.finanzas.gastos_en_finanzas import GastosEnFinanzas
from tickets.infrastructure.ia.extractor_ia import ExtractorIA
from tickets.infrastructure.messaging.cola_de_tickets_celery import ColaDeTicketsCelery
from tickets.infrastructure.messaging.cola_de_tickets_sqs import ColaDeTicketsSqs
from tickets.infrastructure.messaging.publicador_eventos_django import PublicadorEventosDjango
from tickets.infrastructure.ocr.lector_tesseract import LectorTesseract
from tickets.infrastructure.remoto.api_de_tickets_http import ApiDeTicketsHttp


def cola_de_tickets() -> IColaDeTickets:
    """Módulo 86b: quién lee los tickets subidos. TICKETS_COLA = "celery" (el worker con Tesseract) o "sqs" (la
    Lambda). Lo único que cambia entre las dos: este adapter. Los use cases no lo saben."""
    return ColaDeTicketsSqs() if settings.TICKETS_COLA == "sqs" else ColaDeTicketsCelery()


def _transaccion_y_eventos() -> dict:
    return {"uow": UnidadDeTrabajoDjango(), "eventos": PublicadorEventosDjango(cola_de_tickets())}


def subir_ticket() -> ISubirTicketUseCase:
    return SubirTicketUseCase(
        tickets=TicketCommandRepositoryORM(), gastos=GastosEnFinanzas(), **_transaccion_y_eventos()
    )


def procesar_ticket() -> IProcesarTicketUseCase:
    return ProcesarTicketUseCase(
        tickets=TicketCommandRepositoryORM(),
        lector=LectorTesseract(),
        extractor=ExtractorIA(),
        gastos=GastosEnFinanzas(),
        reloj=RelojDjango(),
        umbral_confianza=settings.TICKETS_UMBRAL_CONFIANZA,  # se lee en cada llamada: override_settings funciona
        **_transaccion_y_eventos(),
    )


def terminar_sin_gasto() -> ITerminarSinGastoUseCase:
    return TerminarSinGastoUseCase(
        tickets=TicketCommandRepositoryORM(), reloj=RelojDjango(), **_transaccion_y_eventos()
    )


def confirmar_ticket() -> IConfirmarTicketUseCase:
    return ConfirmarTicketUseCase(
        tickets=TicketCommandRepositoryORM(), gastos=GastosEnFinanzas(), uow=UnidadDeTrabajoDjango()
    )


def reprocesar_ticket() -> IReprocesarTicketUseCase:
    return ReprocesarTicketUseCase(
        tickets=TicketCommandRepositoryORM(),
        gastos=GastosEnFinanzas(),
        auditoria=AuditoriaDjango(),
        **_transaccion_y_eventos(),
    )


def borrar_ticket() -> IBorrarTicketUseCase:
    return BorrarTicketUseCase(tickets=TicketCommandRepositoryORM(), **_transaccion_y_eventos())


# ── Lectura ──
def listar_tickets() -> IListarTicketsUseCase:
    return ListarTicketsUseCase(tickets=TicketQueryServiceORM())


def obtener_ticket() -> IObtenerTicketUseCase:
    return ObtenerTicketUseCase(tickets=TicketQueryServiceORM())


def rescatar_tickets_atascados() -> IRescatarTicketsAtascadosUseCase:
    return RescatarTicketsAtascadosUseCase(
        tickets=TicketCommandRepositoryORM(), reloj=RelojDjango(), **_transaccion_y_eventos()
    )


def desatascar_ticket() -> IDesatascarTicketUseCase:
    return DesatascarTicketUseCase(
        tickets=TicketCommandRepositoryORM(),
        auditoria=AuditoriaDjango(),
        reloj=RelojDjango(),
        **_transaccion_y_eventos(),
    )


def contar_tickets_atascados() -> IContarTicketsAtascadosUseCase:
    return ContarTicketsAtascadosUseCase(tickets=TicketQueryServiceORM())


def lector_de_tickets() -> ILectorDeTickets:
    """Módulo 97: el OCR, para el asistente (los adjuntos del chat). Lo que tickets ofrece es el port: quién lee y cómo
    (Tesseract, la capa de texto de un PDF) sigue siendo cosa suya."""
    return LectorTesseract()


# ── Módulo 86b: la lectura en una Lambda. Las dos mitades del lado de la app (las llama la API firmada)… ──
def reclamar_para_leer() -> IReclamarParaLeerUseCase:
    return ReclamarParaLeerUseCase(tickets=TicketCommandRepositoryORM(), gastos=GastosEnFinanzas())


def entregar_lectura() -> IEntregarLecturaUseCase:
    return EntregarLecturaUseCase(
        tickets=TicketCommandRepositoryORM(),
        gastos=GastosEnFinanzas(),
        reloj=RelojDjango(),
        umbral_confianza=settings.TICKETS_UMBRAL_CONFIANZA,
        **_transaccion_y_eventos(),
    )


# …y lo que corre en la Lambda: sin base de datos, habla con la app por la API
def api_de_tickets() -> IApiDeTickets:
    if settings.TICKETS_LAMBDA_AUTENTICACION == "oauth":  # ejercicio 3 del 119: client credentials + private_key_jwt
        from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
        from core.infrastructure.identidad.fabrica import tokens_de_servicio

        auth = AuthDeServicio(tokens_de_servicio(), None, frozenset({"tickets:leer"}))  # sin audiencia: la API
        return ApiDeTicketsHttp(origen=settings.TICKETS_API_URL, auth=auth)
    return ApiDeTicketsHttp(origen=settings.TICKETS_API_URL, secreto=settings.TICKETS_LAMBDA_SECRETO)


def leer_ticket_en_remoto() -> ILeerTicketEnRemotoUseCase:
    return LeerTicketEnRemotoUseCase(api=api_de_tickets(), lector=LectorTesseract(), extractor=ExtractorIA())
