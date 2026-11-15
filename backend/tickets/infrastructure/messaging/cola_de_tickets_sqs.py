# tickets/infrastructure/messaging/cola_de_tickets_sqs.py — IColaDeTickets con SQS (módulo 86b)
import json
from functools import cache

import boto3
from django.conf import settings

from tickets.application.ports.i_cola_de_tickets import IColaDeTickets


@cache
def _sqs():
    return boto3.client("sqs", region_name=settings.AWS_REGION)  # las credenciales: el rol de la EC2


class ColaDeTicketsSqs(IColaDeTickets):
    """Una cola SQS que lee una Lambda (módulo 86b). En el mensaje, solo el id: nada del ticket (ni nombres, ni
    importes) queda en la cola, en la DLQ ni en sus logs. Lo demás lo pide la Lambda a la API, firmado."""

    def encolar(self, ticket_id: int) -> None:
        _sqs().send_message(QueueUrl=settings.TICKETS_SQS_URL, MessageBody=json.dumps({"ticket_id": ticket_id}))
