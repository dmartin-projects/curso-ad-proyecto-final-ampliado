# tickets/tests/fakes/api_de_tickets_fake.py — IApiDeTickets: la API, en memoria (módulo 86b)
from tickets.application.entregar_lectura_use_case.dtos.entregar_lectura_input_dto import EntregarLecturaInputDTO
from tickets.application.ports.i_api_de_tickets import IApiDeTickets
from tickets.application.reclamar_para_leer_use_case.dtos.reclamar_para_leer_input_dto import ReclamarParaLeerInputDTO


class ApiDeTicketsFake(IApiDeTickets):
    """Lo que hacen las vistas de la API, sin HTTP: llama a los use cases del lado de la app del mismo Mundo. Así un
    test sigue un ticket de punta a punta (cola → Lambda → app) sin red. `fallos`: cuántas llamadas fallan antes."""

    def __init__(self, mundo):
        self.mundo, self.llamadas, self.fallos = mundo, [], 0

    def _llamar(self, nombre):
        self.llamadas.append(nombre)
        if self.fallos:
            self.fallos -= 1
            raise ConnectionError("la API no responde")

    def reclamar(self, ticket_id):
        self._llamar("reclamar")
        return self.mundo.reclamar_para_leer.ejecutar(ReclamarParaLeerInputDTO(ticket_id))

    def descargar(self, ticket):
        self._llamar("descargar")
        archivo = ticket.url_archivo.removeprefix("https://s3.example.com/").split("?")[0]
        return self.mundo.tickets.archivos[archivo]

    def entregar(self, ticket_id, *, texto, datos=None, ilegible="", fallo=""):
        self._llamar("entregar")
        estado = self.mundo.entregar.ejecutar(
            EntregarLecturaInputDTO(ticket_id, texto, datos=datos, ilegible=ilegible, fallo=fallo)
        )
        return estado or "omitido"
