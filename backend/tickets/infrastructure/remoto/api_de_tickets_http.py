# tickets/infrastructure/remoto/api_de_tickets_http.py — IApiDeTickets por HTTP, firmado (módulo 86b); o, en el
# ejercicio 3 del 119, con un token de client credentials (la Lambda, cliente tickets-lambda, con private_key_jwt)
import json

import httpx

from core.infrastructure.security.firma_de_peticiones import cabeceras
from tickets.application.ports.i_api_de_tickets import IApiDeTickets
from tickets.domain.read_models.ticket_para_leer import TicketParaLeer
from tickets.infrastructure.database.mappers.ticket_mapper import datos_a_json

TIEMPO = httpx.Timeout(20, connect=5)  # la API responde enseguida: lo lento (OCR, IA) es de la Lambda


class ApiDeTicketsHttp(IApiDeTickets):
    """La Lambda habla con la API como un webhook: cada petición, firmada (HMAC) con un secreto que comparten. Los
    4xx y 5xx se propagan (raise_for_status): el mensaje se marca como fallido y SQS lo vuelve a entregar."""

    def __init__(
        self, *, origen: str, secreto: str = "", auth: httpx.Auth | None = None, cliente: httpx.Client | None = None
    ):
        self.origen, self.secreto, self.auth = origen.rstrip("/"), secreto, auth
        self.http = cliente or httpx.Client(timeout=TIEMPO)

    def _post(self, ruta: str, cuerpo: dict) -> httpx.Response:
        datos = json.dumps(cuerpo, separators=(",", ":")).encode()
        # Ejercicio 3 del 119: con `auth` (AuthDeServicio), el token en vez de la firma
        firma = {} if self.auth is not None else cabeceras(self.secreto, "POST", ruta, datos)
        cabeceras_ = {"Content-Type": "application/json", **firma}
        r = self.http.post(
            self.origen + ruta, content=datos, headers=cabeceras_, auth=self.auth or httpx.USE_CLIENT_DEFAULT
        )
        r.raise_for_status()
        return r

    def reclamar(self, ticket_id):
        r = self._post(f"/api/v1/interno/tickets/{ticket_id}/reclamar/", {})
        if r.status_code == 204:
            return None
        j = r.json()
        return TicketParaLeer(
            ticket_id=j["ticket_id"],
            tipo_archivo=j["tipo_archivo"],
            url_archivo=j["url_archivo"],
            texto=j["texto"],
            categorias=tuple(j["categorias"]),
        )

    def descargar(self, ticket):
        # La URL firmada de S3 ya lleva su permiso (y caduca en 5 min): sin credenciales ni cabeceras nuestras
        r = self.http.get(ticket.url_archivo)
        r.raise_for_status()
        return r.content

    def entregar(self, ticket_id, *, texto, datos=None, ilegible="", fallo=""):
        cuerpo = {"texto": texto, "ilegible": ilegible, "fallo": fallo}
        if datos is not None:
            cuerpo["datos"] = datos_a_json(datos)
        return self._post(f"/api/v1/interno/tickets/{ticket_id}/entregar/", cuerpo).json()["estado"]
