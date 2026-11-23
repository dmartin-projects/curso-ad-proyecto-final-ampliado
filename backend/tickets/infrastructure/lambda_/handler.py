# tickets/infrastructure/lambda_/handler.py — adapter de entrada: un lote de mensajes de SQS (módulo 86b)
"""El punto de entrada de la Lambda (CMD de su imagen): tickets.infrastructure.lambda_.handler.manejar.

Como una tarea de Celery: traduce el mensaje a un input DTO, pide el use case al container y no tiene lógica de
negocio. Lo propio de SQS es el LOTE: con *partial batch response* (ReportBatchItemFailures en el event source
mapping) se devuelven solo los mensajes que fallaron, y solo esos vuelven a la cola. Sin ella, un fallo devolvería
el lote entero y los tickets ya leídos se leerían otra vez (idempotente, pero OCR e IA pagados dos veces).

El timeout de la función es del LOTE (hasta 5 tickets seguidos), y un timeout es un fallo de la invocación: vuelve
el lote entero, sin partial batch response. Por eso un ticket solo se empieza si queda tiempo para el peor caso
(la IA hasta IA_TIMEOUT); si no, vuelve a la cola sin leerse, como fallido."""

import json
import logging
import os

import django
from django.conf import settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.lambda_")
django.setup()  # una vez por instancia (el arranque en frío); las invocaciones siguientes lo reutilizan

from tickets.application.leer_ticket_en_remoto_use_case.dtos.leer_ticket_en_remoto_input_dto import (  # noqa: E402
    LeerTicketEnRemotoInputDTO,
)
from tickets.infrastructure import container  # noqa: E402
from tickets.infrastructure.ia.configuracion_ia_exception import ConfiguracionIAException  # noqa: E402

logger = logging.getLogger(__name__)


def _margen_ms() -> int:
    """El peor caso de un ticket: la IA hasta su timeout, más el OCR y las dos llamadas a la API."""
    return int((settings.IA_TIMEOUT + 15) * 1000)


def manejar(evento: dict, contexto=None) -> dict:
    fallidos = []
    registros = evento.get("Records", [])
    for i, registro in enumerate(registros):
        mensaje = registro["messageId"]
        if contexto is not None and contexto.get_remaining_time_in_millis() < _margen_ms():
            logger.warning("Sin tiempo para %s tickets más: vuelven a la cola sin leerse", len(registros) - i)
            fallidos.extend({"itemIdentifier": r["messageId"]} for r in registros[i:])
            break
        try:
            ticket_id = int(json.loads(registro["body"])["ticket_id"])
        except (ValueError, KeyError, TypeError):
            # Nunca va a funcionar: fallido, y tras maxReceiveCount entregas acaba en la DLQ (y su alarma avisa)
            logger.error("Mensaje sin ticket_id válido: %s", mensaje)  # el id del mensaje, nunca su cuerpo
            fallidos.append({"itemIdentifier": mensaje})
            continue
        try:
            try:
                resultado = container.leer_ticket_en_remoto().ejecutar(LeerTicketEnRemotoInputDTO(ticket_id))
            except ConfiguracionIAException as e:  # todos fallarían igual: a `error`, reprocesable (como en Celery)
                # Dentro del try de fuera: si esta entrega falla (la API caída), vuelve ESTE mensaje, no el lote
                resultado = container.api_de_tickets().entregar(ticket_id, texto="", fallo=str(e))
        except Exception:
            logger.exception("Ticket %s: fallo al leerlo (mensaje %s), vuelve a la cola", ticket_id, mensaje)
            fallidos.append({"itemIdentifier": mensaje})
            continue
        logger.info("Ticket %s leído: %s", ticket_id, resultado)
    return {"batchItemFailures": fallidos}
