"""Ejercicio 2 del 122: la saga de timeout completa, con el reloj. El barrido de Beat de verdad (la tarea, el container,
el ORM y el outbox) reenvía con esperas crecientes (10 min, 20, 40) y después da por fallido, con la compensación y el
aviso; y el plazo total corta antes aunque queden intentos."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from conftest import MembresiaFactory
from core.domain.vo.mes import Mes
from eventos.models import EventoPendiente
from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.domain.vo.encargo_de_maquetacion import Entrega
from informes.infrastructure import container
from informes.infrastructure.database.models.informe_mensual_model import InformeMensual
from informes.infrastructure.storage.entregas_en_el_almacen import EntregasEnElAlmacen
from informes.infrastructure.tasks.barrer_encargos_task import barrer_encargos
from notificaciones.models import Notificacion

pytestmark = pytest.mark.django_db
INICIO = datetime(2026, 11, 1, 7, 0, tzinfo=ZoneInfo("Europe/Madrid"))
MIN = 60


@pytest.fixture
def saga(settings, mocker, time_machine, django_capture_on_commit_callbacks):
    settings.INFORMES_ENCARGO_TIMEOUT, settings.INFORMES_ENCARGO_INTENTOS = 10 * MIN, 4
    settings.INFORMES_ENCARGO_FACTOR, settings.INFORMES_ENCARGO_PLAZO = 2.0, 6 * 3600
    mocker.patch.object(EntregasEnElAlmacen, "preparar", return_value=Entrega("https://s3/x", "informes/x.pdf"))
    membresia = MembresiaFactory()
    EventoPendiente.objects.all().delete()
    time_machine.move_to(INICIO)
    entrada = EncargarInformeInputDTO(membresia.hogar_id, Mes(2026, 10), usuario_id=membresia.usuario_id)
    trabajo = container.encargar_informe().ejecutar(entrada).trabajo_id

    def barrer_a(minutos):
        time_machine.move_to(INICIO + timedelta(minutes=minutos))
        with django_capture_on_commit_callbacks(execute=True):
            barrer_encargos()
        informe = InformeMensual.objects.get(trabajo_id=trabajo)
        return informe.estado, informe.intentos

    return barrer_a, trabajo, membresia


def test_reenvia_con_esperas_crecientes_y_luego_da_por_fallido(saga):
    barrer_a, trabajo, membresia = saga
    assert barrer_a(9) == ("pendiente", 1)  # el primero espera 10 min
    assert barrer_a(11) == ("pendiente", 2)  # reenviado a los 11
    assert barrer_a(11 + 19) == ("pendiente", 2)  # el segundo espera 20
    assert barrer_a(11 + 21) == ("pendiente", 3)  # a los 32
    assert barrer_a(32 + 39) == ("pendiente", 3)  # el tercero, 40
    assert barrer_a(32 + 41) == ("pendiente", 4)  # a los 73
    assert barrer_a(73 + 81) == ("fallido", 4)  # el cuarto esperó 80: sin intentos, FALLIDO

    encargos = EventoPendiente.objects.filter(destino="rabbitmq").order_by("id")
    assert [e.propiedades["message_id"] for e in encargos] == [f"{trabajo}.{n}" for n in (1, 2, 3, 4)]
    assert [e.propiedades["expiration"] for e in encargos] == ["600000", "1200000", "2400000", "4800000"]
    informe = InformeMensual.objects.get(trabajo_id=trabajo)
    assert informe.motivo == "Sin respuesta del maquetador tras 4 intentos"
    [aviso] = Notificacion.objects.filter(usuario_id=membresia.usuario_id, tipo="informe_fallido")
    assert "10/2026" in aviso.titulo


def test_el_plazo_de_la_saga_corta_aunque_queden_intentos(saga, settings):
    barrer_a, trabajo, _ = saga
    settings.INFORMES_ENCARGO_PLAZO = 30 * MIN
    assert barrer_a(11) == ("pendiente", 2)
    assert barrer_a(11 + 21) == ("fallido", 2)  # a los 32 min ya se pasó la media hora
    assert InformeMensual.objects.get(trabajo_id=trabajo).motivo == "Fuera de plazo"


def test_la_respuesta_que_llega_entre_barridos_cierra_la_saga(saga):
    from informes.application.recibir_maquetacion_use_case.dtos.respuesta_de_maquetacion_input_dto import (
        RespuestaDeMaquetacionInputDTO,
    )

    barrer_a, trabajo, _ = saga
    assert barrer_a(11) == ("pendiente", 2)
    falla = RespuestaDeMaquetacionInputDTO(trabajo, False, motivo="Color: tiene que ser #rrggbb")
    assert container.recibir_maquetacion().ejecutar(falla) == "fallida"
    assert barrer_a(500) == ("fallido", 2)  # el barrido ya no lo toca
