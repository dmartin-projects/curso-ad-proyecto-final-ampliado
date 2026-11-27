"""Módulo 97, ejercicios: renombrar una carpeta y buscar en las conversaciones."""

import pytest

from asistente.tests.fakes.llm_fake import LLMFake
from asistente.tests.infrastructure.api.v1.test_api_chat import estructurada, eventos, url
from conftest import MembresiaFactory, UsuarioFactory

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.filterwarnings("ignore:StreamingHttpResponse must consume asynchronous iterators"),
]


def test_renombrar_una_carpeta(casa, cliente):
    ana, hogar = casa
    c = cliente(ana)
    viaje = c.post(url(hogar, "carpetas"), {"nombre": "Viaje"}, format="json").json()
    c.post(url(hogar, "carpetas"), {"nombre": "Casa"}, format="json")

    r = c.patch(url(hogar, "carpetas", viaje["id"]), {"nombre": " Lisboa "}, format="json")
    assert r.status_code == 200 and r.json() == {"id": viaje["id"], "nombre": "Lisboa", "conversaciones": 0}
    assert c.patch(url(hogar, "carpetas", viaje["id"]), {"nombre": "Casa"}, format="json").status_code == 400
    assert c.patch(url(hogar, "carpetas", viaje["id"]), {"nombre": ""}, format="json").status_code == 400

    luis = UsuarioFactory()
    MembresiaFactory(usuario=luis, hogar=hogar)
    assert cliente(luis).patch(url(hogar, "carpetas", viaje["id"]), {"nombre": "Mía"}, format="json").status_code == 404


def test_buscar_en_el_titulo_y_en_los_mensajes_sin_tildes(casa, cliente, llm):
    ana, hogar = casa
    c = cliente(ana)
    luz = c.post(url(hogar), {}, format="json").json()["conversacion"]["id"]
    c.patch(url(hogar, "conversaciones", luz), {"titulo": "Factura de la luz"}, format="json")
    cafe = c.post(url(hogar), {}, format="json").json()["conversacion"]["id"]
    llm.guion += [LLMFake.responder("En cafés, 42,10 €."), estructurada("En cafés, 42,10 €.")]
    eventos(c.post(url(hogar, "conversaciones", cafe, "preguntar"), {"texto": "¿Y en CAFÉ?"}, format="json"))

    def buscar(q):
        return [x["id"] for x in c.get(url(hogar), {"q": q}).json()]

    assert buscar("LUZ") == [luz]
    assert buscar("cafe") == [cafe]  # en la pregunta y en la respuesta: una vez
    assert buscar("factura cafe") == []
    assert sorted(buscar("  ")) == sorted([luz, cafe])  # vacía: todas


@pytest.mark.parametrize("carpeta", ["abc", "0", "-1"])
def test_una_carpeta_que_no_es_un_numero_es_un_400(casa, cliente, carpeta):
    ana, hogar = casa
    r = cliente(ana).get(url(hogar), {"carpeta": carpeta})
    assert r.status_code == 400 and "carpeta" in r.json()["errors"]  # y no un 500 (módulo 39)
