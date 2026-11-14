"""Los ejercicios del 107: apagar sin reiniciar, todo lo suyo en un JSON y la disponibilidad como métrica."""

import json
from datetime import timedelta

import pytest
import time_machine
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from asistente.domain.bo.conversacion import Conversacion
from asistente.domain.bo.recuerdo import Recuerdo
from asistente.domain.vo.mensaje import Mensaje
from asistente.domain.vo.mensaje_de_conversacion import MensajeDeConversacion
from asistente.infrastructure.database.models.valoracion_model import Valoracion as ValoracionModel
from asistente.infrastructure.database.repositories.conversacion_command_repository_orm import (
    ConversacionCommandRepositoryORM,
)
from asistente.infrastructure.database.repositories.recuerdo_command_repository_orm import (
    RecuerdoCommandRepositoryORM,
)
from asistente.infrastructure.metrics.metricas_asistente import _disponible
from asistente.tests.infrastructure.api.v1.test_api_chat import url
from conftest import MembresiaFactory, UsuarioFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def sin_estado():
    cache.clear()


def test_apagar_sin_reiniciar_hasta_que_alguien_lo_encienda(casa, cliente, capsys):
    ana, hogar = casa
    call_command("interruptor_asistente", "apagar", "--motivo", "Inyección nueva en los extractos")
    cache.clear()  # Redis vaciado, o una clave que allkeys-lru se ha llevado: sigue apagado (está en la base de datos)
    assert cliente(ana).get(url(hogar, "estado")).json()["motivo"] == "apagado"
    with time_machine.travel(timezone.now() + timedelta(days=2)):  # ni pasado mucho tiempo: sin caducidad
        assert cliente(ana).get(url(hogar, "estado")).json()["motivo"] == "apagado"
    call_command("interruptor_asistente", "estado")
    assert "sin fin. Inyección nueva en los extractos" in capsys.readouterr().out
    call_command("interruptor_asistente", "encender")
    assert cliente(ana).get(url(hogar, "estado")).json()["activo"] is True


def test_apagar_unos_minutos_para_un_mantenimiento(casa, cliente):
    ana, hogar = casa
    call_command("interruptor_asistente", "apagar", "--minutos", "5")
    assert cliente(ana).get(url(hogar, "estado")).json()["motivo"] == "apagado"
    with time_machine.travel(timezone.now() + timedelta(minutes=6)):
        assert cliente(ana).get(url(hogar, "estado")).json()["activo"] is True


def test_mis_datos_solo_los_mios_y_como_los_veo(casa, cliente):
    ana, hogar = casa
    luis = UsuarioFactory()
    MembresiaFactory(hogar=hogar, usuario=luis, rol="editor")
    repo = ConversacionCommandRepositoryORM()
    for usuario, texto in ((ana, "¿Cuánto en septiembre?"), (luis, "Lo de Luis")):
        c = Conversacion(usuario.pk, hogar.pk)
        c.titular(texto)
        repo.guardar(c)
        ids = repo.anadir(
            c.id,
            [
                MensajeDeConversacion(Mensaje.usuario(texto), visible=True, texto=texto),
                MensajeDeConversacion(Mensaje.modelo("900 €."), visible=True, texto="900 €."),
            ],
        )
        ValoracionModel.objects.create(  # módulo 103: también cómo valoró cada respuesta
            mensaje_id=ids[1], usuario=usuario, hogar=hogar, valor="mal", comentario="No cuadra", creada=timezone.now()
        )
    RecuerdoCommandRepositoryORM().guardar(Recuerdo(ana.pk, hogar.pk, "Somos tres en casa.", timezone.now()))

    r = cliente(ana).get(url(hogar, "mis-datos"))

    assert r["Content-Disposition"] == f'attachment; filename="asistente-hogar-{hogar.pk}.json"'
    datos = json.loads(r.content)
    assert [c["titulo"] for c in datos["conversaciones"]] == ["¿Cuánto en septiembre?"]
    pregunta, respuesta = datos["conversaciones"][0]["mensajes"]
    assert (pregunta["texto"], "valoracion" in pregunta) == ("¿Cuánto en septiembre?", False)
    assert respuesta["valoracion"] == {"valor": "mal", "comentario": "No cuadra"}
    assert [x["texto"] for x in datos["recuerdos"]] == ["Somos tres en casa."]


def test_la_disponibilidad_como_metrica(settings):
    (activo,) = _disponible(None)
    assert (activo.value, activo.attributes) == (1, {"motivo": "activo"})
    settings.ASISTENTE_ACTIVO = False
    (apagado,) = _disponible(None)
    assert (apagado.value, apagado.attributes) == (0, {"motivo": "apagado"})
