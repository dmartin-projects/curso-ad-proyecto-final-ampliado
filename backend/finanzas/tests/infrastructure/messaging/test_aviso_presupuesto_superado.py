"""El aviso de presupuesto superado se envía en on_commit: para entonces, otra petición puede haberlo borrado."""

from datetime import date

import pytest

from conftest import PresupuestoFactory
from core.domain.vo.dinero import Dinero
from core.infrastructure.signals.red_de_seguridad import escrituras_directas
from finanzas.infrastructure.database.models.presupuesto_model import Presupuesto as PresupuestoModel
from finanzas.infrastructure.messaging.publicador_eventos_django import _avisar_presupuesto_superado
from finanzas.infrastructure.signals import finanzas_signals

pytestmark = pytest.mark.django_db
OCTUBRE = date(2026, 10, 1)


@pytest.fixture
def avisos():
    recibidos = []

    def receptor(sender, presupuesto, **kwargs):
        recibidos.append(presupuesto)

    finanzas_signals.presupuesto_superado.connect(receptor, weak=False, dispatch_uid="test_avisos")
    yield recibidos
    finanzas_signals.presupuesto_superado.disconnect(dispatch_uid="test_avisos")


def test_avisa_con_lo_gastado(avisos):
    p = PresupuestoFactory(mes=OCTUBRE)
    _avisar_presupuesto_superado(p.pk, Dinero("-120"))
    assert [(a.pk, a.gastado) for a in avisos] == [(p.pk, Dinero("-120").cantidad)]


def test_presupuesto_borrado_antes_del_aviso_no_falla(avisos):
    pk = PresupuestoFactory(mes=OCTUBRE).pk
    with escrituras_directas():  # "otra petición" lo borra
        PresupuestoModel.objects.filter(pk=pk).delete()
    _avisar_presupuesto_superado(pk, Dinero("-120"))  # sin el filter().first(): DoesNotExist en la task
    assert avisos == []


def test_un_receptor_que_falla_no_impide_los_demas_ni_lanza(avisos):
    # Se envía en on_commit: la alerta ya está marcada. Si lanzara, la tarea fallaría y su reintento no volvería a
    # avisar (la marca no se deshace): solo se perdería el aviso de los demás receptores
    def roto(sender, presupuesto, **kwargs):
        raise ConnectionError("Redis caído")

    finanzas_signals.presupuesto_superado.connect(roto, weak=False, dispatch_uid="test_roto")
    try:
        p = PresupuestoFactory(mes=OCTUBRE)
        _avisar_presupuesto_superado(p.pk, Dinero("-120"))
    finally:
        finanzas_signals.presupuesto_superado.disconnect(dispatch_uid="test_roto")
    assert [a.pk for a in avisos] == [p.pk]
