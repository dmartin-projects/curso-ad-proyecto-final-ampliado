"""Módulo 107: la purga busca las conversaciones más antiguas de todos, por tandas: con su índice, no recorriendo la
tabla entera en cada tanda."""

from datetime import UTC, datetime

import pytest
from django.db import connection

from asistente.infrastructure.database.models.conversacion_model import Conversacion

pytestmark = pytest.mark.django_db


def test_las_antiguas_se_buscan_por_su_indice():
    consulta = Conversacion.objects.filter(actualizado__lt=datetime(2026, 1, 1, tzinfo=UTC)).order_by("actualizado")
    sql, params = consulta[:200].query.sql_with_params()
    with connection.cursor() as c:
        c.execute("set local enable_seqscan = off")  # con una tabla vacía, el planificador elegiría recorrerla
        c.execute(f"explain {sql}", params)
        plan = "\n".join(f[0] for f in c.fetchall())
    assert "asistente_conv_antigua" in plan, plan
