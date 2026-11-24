"""Módulo 86b: el ticket lo lee una Lambda. De punta a punta con las piezas de verdad salvo AWS y la IA: la subida
encola en SQS (moto), el handler de la Lambda lee el mensaje y habla con las vistas de Django por HTTP firmado."""

import json
from urllib.parse import urlsplit

import boto3
import httpx
import pytest
from django.core.files.storage import default_storage
from django.test import Client
from moto import mock_aws

from core.infrastructure.security.firma_de_peticiones import cabeceras
from finanzas.models import Movimiento
from tickets.infrastructure.lambda_ import handler
from tickets.infrastructure.messaging import cola_de_tickets_sqs
from tickets.infrastructure.remoto.api_de_tickets_http import ApiDeTicketsHttp
from tickets.models import Ticket
from tickets.tests.conftest import URL_IA, datos_ia, respuesta_ia
from tickets.tests.infrastructure.api.v1.test_api import escenario, subir, url  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db
E_ = Ticket.Estado
SECRETO = "secreto-de-prueba"


@pytest.fixture
def cola(settings, monkeypatch):
    """Una cola SQS simulada y la app configurada para usarla."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    cola_de_tickets_sqs._sqs.cache_clear()
    with mock_aws():
        sqs = boto3.client("sqs", region_name="eu-west-1")
        settings.TICKETS_COLA = "sqs"
        settings.TICKETS_SQS_URL = sqs.create_queue(QueueName="gastos-tickets")["QueueUrl"]
        settings.TICKETS_LAMBDA_SECRETO = SECRETO
        yield sqs
    cola_de_tickets_sqs._sqs.cache_clear()


def _recibir(sqs, url_cola):
    mensajes = sqs.receive_message(QueueUrl=url_cola, MaxNumberOfMessages=10).get("Messages", [])
    return {"Records": [{"messageId": m["MessageId"], "body": m["Body"]} for m in mensajes]}


@pytest.fixture
def lambda_contra_django(monkeypatch, django_capture_on_commit_callbacks):
    """La Lambda, con su cliente HTTP apuntando a Django (sin red): la firma se comprueba en las vistas de verdad.
    El archivo se "descarga" de la URL que da el storage de los tests."""
    django = Client()

    def responder(peticion: httpx.Request) -> httpx.Response:
        if peticion.url.path.startswith("/media/"):
            return httpx.Response(200, content=default_storage.open(peticion.url.path.removeprefix("/media/")).read())
        cabeceras_ = {k: v for k, v in peticion.headers.items() if k.lower().startswith("x-firma")}
        with django_capture_on_commit_callbacks(execute=True):  # lo que la vista deja para on_commit
            r = django.generic(
                peticion.method, peticion.url.raw_path.decode(), peticion.content,
                content_type=peticion.headers.get("content-type", ""), headers=cabeceras_,
            )  # fmt: skip
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": r.get("Content-Type", "")})

    http = httpx.Client(base_url="https://api.test", transport=httpx.MockTransport(responder))
    api = ApiDeTicketsHttp(origen="https://api.test", secreto=SECRETO, cliente=http)
    monkeypatch.setattr(handler.container, "api_de_tickets", lambda: api)
    return api


def test_de_la_subida_a_la_lambda_y_vuelta(escenario, subir, cola, lambda_contra_django, respx_mock, settings):  # noqa: F811
    hogar, roles, cuenta, _ = escenario
    respx_mock.post(URL_IA).mock(return_value=respuesta_ia(datos_ia()))

    r = subir(hogar, roles["miembro"], cuenta)
    assert r.status_code == 202
    ticket_id = r.json()["id"]

    evento = _recibir(cola, settings.TICKETS_SQS_URL)
    assert [json.loads(m["body"]) for m in evento["Records"]] == [{"ticket_id": ticket_id}]  # solo el id

    assert handler.manejar(evento) == {"batchItemFailures": []}
    ticket = Ticket.objects.get(pk=ticket_id)
    assert ticket.estado == E_.PROCESADO and ticket.texto_ocr.startswith("MERCADONA")
    assert Movimiento.objects.filter(hogar=hogar).count() == 1

    # SQS entrega "al menos una vez": el mismo mensaje otra vez no crea otro gasto ni vuelve a llamar a la IA
    llamadas_ia = respx_mock.calls.call_count
    assert handler.manejar(evento) == {"batchItemFailures": []}
    assert Movimiento.objects.filter(hogar=hogar).count() == 1 and respx_mock.calls.call_count == llamadas_ia


def test_con_la_ia_caida_el_mensaje_vuelve_a_la_cola_y_el_ticket_espera(
    escenario,  # noqa: F811 — las fixtures importadas de test_api.py (arriba)
    subir,  # noqa: F811
    cola,
    lambda_contra_django,
    respx_mock,
    settings,
):
    hogar, roles, cuenta, _ = escenario
    respx_mock.post(URL_IA).mock(return_value=httpx.Response(503))
    ticket_id = subir(hogar, roles["miembro"], cuenta).json()["id"]
    evento = _recibir(cola, settings.TICKETS_SQS_URL)

    respuesta = handler.manejar(evento)

    assert respuesta == {"batchItemFailures": [{"itemIdentifier": evento["Records"][0]["messageId"]}]}
    assert Ticket.objects.get(pk=ticket_id).estado == E_.PROCESANDO  # el siguiente intento, o el barrido de beat


def _post(ruta, cuerpo=b"{}", secreto=SECRETO, **extra):
    return Client().post(ruta, cuerpo, content_type="application/json", headers=cabeceras(secreto, "POST", ruta, cuerpo), **extra)  # fmt: skip


@pytest.mark.parametrize("accion", ["reclamar", "entregar"])
def test_sin_firma_o_con_otro_secreto_no_entra_nadie(cola, accion):
    ruta = f"/api/v1/interno/tickets/1/{accion}/"
    assert Client().post(ruta, {}, content_type="application/json").status_code == 403
    assert _post(ruta, secreto="otro").status_code == 403


def test_la_firma_cubre_la_ruta_y_un_ticket_terminado_no_se_reclama(escenario, subir, cola, settings):  # noqa: F811
    hogar, roles, cuenta, _ = escenario
    ticket_id = subir(hogar, roles["miembro"], cuenta).json()["id"]
    ruta = f"/api/v1/interno/tickets/{ticket_id}/reclamar/"
    firmada_para_otro = cabeceras(SECRETO, "POST", "/api/v1/interno/tickets/999/reclamar/", b"{}")
    assert Client().post(ruta, b"{}", content_type="application/json", headers=firmada_para_otro).status_code == 403

    para_leer = _post(ruta).json()
    assert (para_leer["ticket_id"], para_leer["categorias"]) == (ticket_id, ["Supermercado"])
    assert urlsplit(para_leer["url_archivo"]).path.startswith("/media/tickets/")

    Ticket.objects.filter(pk=ticket_id).update(estado=E_.PROCESADO)
    assert _post(ruta).status_code == 204


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"texto": "x"},  # ni datos, ni ilegible, ni fallo
        {"texto": "x", "ilegible": "a", "fallo": "b"},  # dos
        {"texto": "x", "datos": datos_ia(total=-3)},  # firmado, pero es una entrada externa: se valida
    ],
)
def test_una_entrega_mal_formada_es_un_400(cola, cuerpo):
    assert _post("/api/v1/interno/tickets/1/entregar/", json.dumps(cuerpo).encode()).status_code == 400


def test_entregar_un_ticket_que_ya_no_existe_no_es_un_error(cola):
    cuerpo = json.dumps({"texto": "", "datos": datos_ia()}).encode()
    r = _post("/api/v1/interno/tickets/424242/entregar/", cuerpo)
    assert (r.status_code, r.json()) == (200, {"estado": "omitido"})
