# tickets/application/leer_ticket_en_remoto_use_case/leer_ticket_en_remoto_use_case.py (módulo 86b)
from tickets.application.leer_ticket_en_remoto_use_case.dtos.leer_ticket_en_remoto_input_dto import (
    LeerTicketEnRemotoInputDTO,
)
from tickets.application.leer_ticket_en_remoto_use_case.i_leer_ticket_en_remoto_use_case import (
    ILeerTicketEnRemotoUseCase,
)
from tickets.application.ports.i_api_de_tickets import IApiDeTickets
from tickets.application.ports.i_extractor_de_datos import IExtractorDeDatos
from tickets.application.ports.i_lector_de_tickets import ILectorDeTickets
from tickets.domain.exceptions.datos_ilegibles_exception import DatosIlegiblesException


class LeerTicketEnRemotoUseCase(ILeerTicketEnRemotoUseCase):
    """Lo que hace la Lambda con cada mensaje: reclamar, OCR, IA y entregar. Lo lento (y lo que pide memoria: el OCR)
    pasa aquí; lo que escribe, en la app. Los mismos lector y extractor que el worker de Celery.

    Los errores pasajeros (red, 429 de la IA, la API caída) se propagan: el handler marca el mensaje como fallido y
    SQS lo vuelve a entregar. Reclamar y entregar son idempotentes, así que repetir es seguro."""

    def __init__(self, *, api: IApiDeTickets, lector: ILectorDeTickets, extractor: IExtractorDeDatos):
        self.api, self.lector, self.extractor = api, lector, extractor

    def ejecutar(self, entrada: LeerTicketEnRemotoInputDTO) -> str:
        ticket = self.api.reclamar(entrada.ticket_id)
        if ticket is None:
            return "omitido"
        if ticket.texto:  # el de un intento anterior, que sirvió
            texto, imagen = ticket.texto, None
        else:
            lectura = self.lector.leer(self.api.descargar(ticket), ticket.tipo_archivo)
            texto, imagen = lectura.texto, None if lectura.es_util else lectura.imagen_png
        try:
            datos = self.extractor.extraer(texto, list(ticket.categorias), imagen)
        except DatosIlegiblesException as e:  # reintentar no lo arreglará: que lo complete la persona
            return self.api.entregar(ticket.ticket_id, texto=texto, ilegible=str(e.mensaje))
        return self.api.entregar(ticket.ticket_id, texto=texto, datos=datos)
