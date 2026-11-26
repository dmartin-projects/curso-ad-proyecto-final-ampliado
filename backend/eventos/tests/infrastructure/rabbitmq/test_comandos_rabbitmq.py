"""Los comandos del outbox por RabbitMQ de verdad (módulo 122): el broker los publica con confirmación y su user_id, y
el relay los marca y avisa (la signal) solo cuando el broker los tiene."""

import json
from datetime import UTC, datetime

import pytest

from conftest import HogarFactory
from core.domain.vo.mes import Mes
from eventos.domain.bo.evento_pendiente import EventoPendiente
from eventos.domain.enums.destino import Destino
from eventos.domain.exceptions.publicacion_no_confirmada_exception import PublicacionNoConfirmadaException
from eventos.domain.vo.mensaje import Mensaje
from eventos.infrastructure.messaging.broker_rabbitmq import BrokerRabbitMQ
from eventos.infrastructure.relay.publicar_lote import publicar_comandos
from eventos.models import EventoPendiente as EventoPendienteModel
from eventos.tests.infrastructure.rabbitmq.broker import conectar, contar, esperar
from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.infrastructure import container as informes
from informes.models import InformeMensual

OCT = Mes(2026, 10)
ENCARGO = "gastos.maquetador.v1.MaquetarInformeEncargo"  # el type del contrato (contratos/asyncapi/maquetador.yaml)


def comando(i=1, clave="maquetador.encargos"):
    m = Mensaje(
        "maquetador.encargos", clave, ENCARGO, {"trabajoId": "t"}, Destino.RABBITMQ,
        {"message_id": f"t.{i}", "correlation_id": "t", "reply_to": "gastos.informes.respuestas", "headers": {"x-intento": i}},
    )  # fmt: skip
    return EventoPendiente(i, m, "", datetime.now(UTC))


def test_el_broker_publica_con_confirmacion_y_su_user_id(vhost):
    c = conectar("gastos-comandos", vhost)
    BrokerRabbitMQ(c, usuario="gastos-comandos").publicar([comando(1), comando(2)])
    c.release()
    primero = esperar("maquetador.encargos", vhost, usuario="maquetador")
    p = primero.properties
    assert (p["user_id"], p["type"], p["correlation_id"], p["reply_to"]) == (
        "gastos-comandos", ENCARGO, "t", "gastos.informes.respuestas"
    )  # fmt: skip
    assert p["delivery_mode"] == 2 and p["content_type"] == "application/json" and p["message_id"] == "t.1"
    assert json.loads(primero.body) == {"trabajoId": "t"}
    assert contar("maquetador.encargos", vhost, usuario="maquetador") == 1  # el segundo


def test_un_mensaje_sin_cola_no_se_confirma(vhost):
    """mandatory: el exchange no lo lleva a ninguna cola (routing key sin binding) → no se marca como publicado."""
    c = conectar("gastos-comandos", vhost)
    with pytest.raises(PublicacionNoConfirmadaException, match="NO_ROUTE|unroutable|312"):
        BrokerRabbitMQ(c, usuario="gastos-comandos").publicar([comando(1, clave="sin-cola")])
    BrokerRabbitMQ(c, usuario="gastos-comandos").publicar([comando(2)])  # la conexión se recupera sola
    c.release()


def test_con_el_usuario_que_no_es_no_se_confirma(vhost):
    c = conectar("gastos-respuestas", vhost)
    with pytest.raises(PublicacionNoConfirmadaException, match="ACCESS_REFUSED"):
        BrokerRabbitMQ(c, usuario="gastos-respuestas").publicar([comando(1)])
    c.release()


@pytest.fixture
def encargar(db, mocker):
    """El EncargarInformeUseCase del container de informes (ORM y outbox de verdad); la URL de subida, de mentira (no
    hay S3 en los tests)."""
    from informes.domain.vo.encargo_de_maquetacion import Entrega

    mocker.patch(
        "informes.infrastructure.storage.entregas_en_el_almacen.EntregasEnElAlmacen.preparar",
        return_value=Entrega("https://s3.example/informes/x.pdf", "informes/x.pdf"),
    )
    EventoPendienteModel.objects.all().delete()
    return informes.encargar_informe()


def test_el_encargo_sale_por_el_relay_y_el_informe_pasa_a_encargado(
    vhost, encargar, django_capture_on_commit_callbacks
):
    hogar = HogarFactory()
    salida = encargar.ejecutar(EncargarInformeInputDTO(hogar.pk, OCT))
    assert InformeMensual.objects.get(trabajo_id=salida.trabajo_id).estado == "pendiente"
    [fila] = EventoPendienteModel.objects.filter(destino="rabbitmq")
    assert fila.publicado is None and fila.tipo == ENCARGO

    c = conectar("gastos-comandos", vhost)
    assert publicar_comandos(c, usuario="gastos-comandos") == 1
    c.release()

    fila.refresh_from_db()
    assert fila.publicado is not None  # confirmado por el broker
    assert InformeMensual.objects.get(trabajo_id=salida.trabajo_id).estado == "encargado"  # la signal
    m = esperar("maquetador.encargos", vhost, usuario="maquetador")
    assert m.properties["correlation_id"] == salida.trabajo_id and m.properties["user_id"] == "gastos-comandos"
    cuerpo = json.loads(m.body)
    assert cuerpo["trabajoId"] == salida.trabajo_id and cuerpo["peticion"]["datos"]["hogar"] == hogar.nombre
    assert m.properties["application_headers"]["x-version-esquema"] == "1"


def test_si_rabbitmq_no_confirma_el_encargo_espera_en_el_outbox(vhost, encargar):
    salida = encargar.ejecutar(EncargarInformeInputDTO(HogarFactory().pk, OCT))
    c = conectar("gastos-respuestas", vhost)  # un usuario sin permiso de escritura: el broker no lo acepta
    with pytest.raises(PublicacionNoConfirmadaException):
        publicar_comandos(c, usuario="gastos-respuestas")
    c.release()
    assert EventoPendienteModel.objects.get(destino="rabbitmq").publicado is None
    assert InformeMensual.objects.get(trabajo_id=salida.trabajo_id).estado == "pendiente"
