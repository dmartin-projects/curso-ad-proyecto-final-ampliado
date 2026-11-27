"""Módulo 103: 👍 y 👎 en la API, la versión del prompt que contestó, y la cola de revisión con su borrador de caso."""

from io import StringIO

import pytest
import yaml
from django.core.management import call_command

from asistente.application.agent.instrucciones import VERSION
from asistente.infrastructure.database.models.valoracion_model import Valoracion as ValoracionModel
from asistente.tests.fakes.llm_fake import LLMFake
from asistente.tests.infrastructure.api.v1.test_api_chat import estructurada, eventos, url
from conftest import MembresiaFactory, UsuarioFactory

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.filterwarnings("ignore:StreamingHttpResponse must consume asynchronous iterators"),
]


@pytest.fixture
def respondida(casa, cliente, llm):
    """Una conversación de Ana con una pregunta y su respuesta (con una tool por medio): (cliente, hogar, ids)."""
    ana, hogar = casa
    c = cliente(ana)
    cid = c.post(url(hogar), {}, format="json").json()["conversacion"]["id"]
    llm.guion += [
        LLMFake.llamar("gasto_por_categoria", mes="2026-09"),
        LLMFake.responder("En septiembre, 900 €."),
        estructurada("En septiembre, 900 €."),
    ]
    eventos(c.post(url(hogar, "conversaciones", cid, "preguntar"), {"texto": "¿Cuánto en septiembre?"}, format="json"))
    pregunta, respuesta = c.get(url(hogar, "conversaciones", cid)).json()["mensajes"]
    return c, hogar, cid, pregunta["id"], respuesta["id"]


def test_un_mal_con_comentario_se_ve_al_volver_y_se_cambia(respondida):
    c, hogar, cid, _, rid = respondida
    ruta = url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion")
    r = c.put(ruta, {"valor": "mal", "comentario": "Eran 776,59 €"}, format="json")
    assert (r.status_code, r.json()) == (200, {"valor": "mal", "comentario": "Eran 776,59 €"})
    assert c.put(ruta, {"valor": "mal", "comentario": "Eran 776,59 €"}, format="json").status_code == 200  # otra vez
    assert ValoracionModel.objects.get().prompt == VERSION  # la versión que la ESCRIBIÓ, guardada con la respuesta

    leida = c.get(url(hogar, "conversaciones", cid)).json()["mensajes"]
    assert [m["valoracion"] for m in leida] == [None, "mal"]
    c.put(ruta, {"valor": "bien"}, format="json")
    assert (ValoracionModel.objects.count(), ValoracionModel.objects.get().comentario) == (1, "")


def test_solo_las_respuestas_completas_de_sus_conversaciones(respondida, cliente):
    c, hogar, cid, pid, rid = respondida
    assert c.put(url(hogar, "conversaciones", cid, "mensajes", pid, "valoracion"), {"valor": "mal"}).status_code == 404
    assert (
        c.put(url(hogar, "conversaciones", cid + 1, "mensajes", rid, "valoracion"), {"valor": "mal"}).status_code == 404
    )
    luis = UsuarioFactory()
    MembresiaFactory(usuario=luis, hogar=hogar, rol="admin")  # ni siendo admin del hogar: es de Ana
    assert (
        cliente(luis)
        .put(url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion"), {"valor": "mal"})
        .status_code
        == 404
    )
    assert ValoracionModel.objects.count() == 0


def test_valores_que_no_son_y_comentarios_largos(respondida):
    c, hogar, cid, _, rid = respondida
    ruta = url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion")
    assert c.put(ruta, {"valor": "regular"}, format="json").status_code == 400
    assert c.put(ruta, {"valor": "mal", "comentario": "x" * 501}, format="json").status_code == 400


def test_quitarla_y_borrar_la_conversacion_se_la_lleva(respondida):
    c, hogar, cid, _, rid = respondida
    ruta = url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion")
    c.put(ruta, {"valor": "mal"}, format="json")
    assert c.delete(ruta).status_code == 204
    assert c.delete(ruta).status_code == 204  # idempotente
    c.put(ruta, {"valor": "mal"}, format="json")
    assert c.delete(url(hogar, "conversaciones", cid)).status_code == 204
    assert ValoracionModel.objects.count() == 0  # va con su respuesta (CASCADE): también con la retención del 107


def test_la_cola_con_la_trayectoria_el_borrador_del_caso_y_la_revision(respondida):
    c, hogar, cid, _, rid = respondida
    c.put(
        url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion"),
        {"valor": "mal", "comentario": "Eran 776,59 €"},
        format="json",
    )
    salida = StringIO()
    call_command("valoraciones", stdout=salida)
    texto = salida.getvalue()
    assert f"{VERSION:<12} 👍    0  👎    1  (100% 👎)" in texto
    assert "2 vueltas · tools: gasto_por_categoria" in texto and "P: ¿Cuánto en septiembre?" in texto

    vid = ValoracionModel.objects.get().pk
    borrador = StringIO()
    call_command("valoraciones", caso=vid, stdout=borrador)
    (caso,) = yaml.safe_load(borrador.getvalue())  # YAML de verdad: se pega en golden.yaml y se reescribe
    assert caso["id"] == "cuanto-en-septiembre"
    assert caso["pregunta"].startswith("REESCRIBIR sobre la casa de los tests:")
    assert "Trayectoria que hubo: gasto_por_categoria en 2 vueltas" in borrador.getvalue()

    call_command("valoraciones", revisar=[str(vid), "caso"], stdout=StringIO())
    salida = StringIO()
    call_command("valoraciones", stdout=salida)
    assert "👎 sin revisar (0)" in salida.getvalue()


def test_la_metrica_por_version_del_prompt(respondida, telemetria):
    c, hogar, cid, _, rid = respondida
    c.put(url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion"), {"valor": "mal"}, format="json")
    assert telemetria.metrica("gastos.asistente.valoraciones") == {
        (("gen_ai.prompt.version", VERSION), ("valor", "bien")): 0,
        (("gen_ai.prompt.version", VERSION), ("valor", "mal")): 1,
    }


def test_mirar_la_cola_deja_rastro_de_quien_sin_el_contenido(respondida, caplog):
    """La cola enseña preguntas de hogares de verdad; quién la mira, a los logs (sin la pregunta ni la respuesta)."""
    c, hogar, cid, _, rid = respondida
    c.put(url(hogar, "conversaciones", cid, "mensajes", rid, "valoracion"), {"valor": "mal"}, format="json")
    with caplog.at_level("INFO", logger="asistente.management.commands.valoraciones"):
        call_command("valoraciones", stdout=StringIO())
    [linea] = [r for r in caplog.records if r.getMessage() == "Valoraciones consultadas"]
    assert linea.quien and "septiembre" not in str(vars(linea))
