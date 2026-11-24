"""El seed de desarrollo (y de los E2E) entra por los use cases, como cualquier otro proceso."""

from datetime import date

import pytest
import time_machine
from django.core.management import CommandError, call_command

from eventos.models import EventoPendiente
from finanzas.models import Movimiento, Presupuesto

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-03-01 10:00", tick=False)
def test_seed():
    call_command("seed", movimientos=30, email="demo@example.com", forzar=True, stdout=None)
    assert Movimiento.objects.count() == 30 + 17  # y las nóminas: la de marzo aún no ha llegado
    assert not Movimiento.objects.filter(comercio__isnull=True).exclude(concepto="NOMINA").exists()
    assert Presupuesto.objects.count() == 1
    assert EventoPendiente.objects.filter(tipo="movimiento.creado").count() == 47  # sus eventos para Kafka


@time_machine.travel("2026-03-01 10:00", tick=False)
def test_una_nomina_por_mes_aunque_se_ejecute_el_dia_1():
    """El día 1 de marzo, las 17 nóminas son de 17 meses distintos y la última es la de febrero (aún no es 28)."""
    call_command("seed", movimientos=0, forzar=True, stdout=None)
    meses = sorted(Movimiento.objects.filter(concepto="NOMINA").values_list("fecha", flat=True))
    assert meses[-1] == date(2026, 2, 28) and meses[0] == date(2024, 10, 28)
    assert len({(f.year, f.month) for f in meses}) == len(meses) == 17


def test_sin_debug_no_se_ejecuta_a_menos_que_se_fuerce(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError, match="solo con DEBUG, o --forzar"):
        call_command("seed", movimientos=0, stdout=None)
    assert not Movimiento.objects.exists()
