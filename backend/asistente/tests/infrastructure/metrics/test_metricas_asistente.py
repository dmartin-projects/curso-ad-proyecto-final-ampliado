"""Módulo 98: los hogares sin cuota, como métrica. Sin el hogar en una etiqueta: se cuentan."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
import time_machine

from asistente.domain.enums.canal_de_consumo import CanalDeConsumo
from asistente.domain.enums.plan import Plan
from asistente.domain.vo.consumo import Consumo
from asistente.domain.vo.uso import Uso
from asistente.infrastructure.database.repositories.consumo_repository_orm import ConsumoRepositoryORM
from asistente.infrastructure.database.repositories.plan_del_hogar_repository_orm import PlanDelHogarRepositoryORM
from conftest import HogarFactory, UsuarioFactory

pytestmark = pytest.mark.django_db
OCT = datetime(2026, 10, 15, tzinfo=UTC)


def apuntar(hogar, coste: str, momento=OCT):
    consumo = Consumo(UsuarioFactory().pk, hogar.pk, CanalDeConsumo.CHAT, "m", Uso(100, 10), Decimal(coste), momento)
    ConsumoRepositoryORM().anotar([consumo])


def test_los_hogares_sin_cuota_como_metrica(telemetria, settings):
    settings.ASISTENTE_PLANES = {
        "basico": {"tokens_dia_persona": 1000, "coste_mes_hogar": "0.50"},
        "plus": {"tokens_dia_persona": 1000, "coste_mes_hogar": "5"},
    }
    agotado, plus, con_margen, de_septiembre = HogarFactory(), HogarFactory(), HogarFactory(), HogarFactory()
    apuntar(agotado, "0.30")
    apuntar(agotado, "0.20")  # 0,50: justo la cuota del básico
    PlanDelHogarRepositoryORM().asignar(plus.pk, Plan.PLUS)
    apuntar(plus, "1.00")  # se pasaría del básico, pero es plus
    apuntar(con_margen, "0.10")
    apuntar(de_septiembre, "9", momento=datetime(2026, 9, 30, tzinfo=UTC))  # otro mes
    with time_machine.travel(datetime(2026, 10, 29, 10, tzinfo=UTC), tick=False):
        assert telemetria.metrica("gastos.asistente.hogares_sin_cuota") == {(): 1}
