"""Ejercicio 2 del 124: Django PRODUCE los eventos de gastos.movimientos; el contrato lo escribe estadísticas, que los
consume (contratos/pacts/estadisticas-gastos-backend.json, de estadisticas/tests/contratos/test_pact_eventos.py), y
aquí se verifica con los mensajes que salen DE VERDAD: el use case de finanzas los deja en el outbox y se leen con lo
mismo que usa el relay para publicarlos (el cuerpo, la clave y las cabeceras de broker_kafka.py)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.db import transaction
from pact import Verifier

from conftest import CategoriaFactory, CuentaFactory
from core.domain.vo.actor import Actor
from eventos.infrastructure.database.repositories.evento_pendiente_command_repository_orm import (
    EventoPendienteCommandRepositoryORM,
)
from eventos.infrastructure.messaging.broker_kafka import _cabeceras
from eventos.models import EventoPendiente
from finanzas.application.modificar_movimiento_use_case.dtos.modificar_movimiento_input_dto import (
    ModificarMovimientoInputDTO,
)
from finanzas.application.registrar_movimiento_use_case.dtos.registrar_movimiento_input_dto import (
    RegistrarMovimientoInputDTO,
)
from finanzas.infrastructure import container as finanzas

PACTS = Path(__file__).parents[4] / "contratos" / "pacts"
pytestmark = pytest.mark.django_db


def como_lo_publica_el_relay(fila) -> dict:
    """Lo que el relay manda a Kafka por cada fila del outbox: el cuerpo, la clave y las cabeceras."""
    with transaction.atomic():  # el relay lee el outbox con SELECT … FOR UPDATE: dentro de una transacción
        [p] = [x for x in EventoPendienteCommandRepositoryORM().pendientes(100) if x.id == fila.pk]
    return {
        "contents": json.dumps(p.mensaje.valor).encode(),
        "metadata": {"clave": p.mensaje.clave, **dict(_cabeceras(p))},
        "content_type": "application/json",
    }


def test_los_movimientos_que_publica_django_son_los_que_lee_estadisticas():
    cuenta = CuentaFactory()
    categoria = CategoriaFactory(hogar=cuenta.hogar)
    EventoPendiente.objects.all().delete()
    sistema = Actor.sistema()
    m = finanzas.registrar_movimiento().ejecutar(
        RegistrarMovimientoInputDTO(cuenta.hogar_id, sistema, cuenta.pk, date(2026, 10, 21), Decimal("-12.50"),
                                    "Pan", categoria_id=categoria.pk)
    )  # fmt: skip
    finanzas.modificar_movimiento().ejecutar(
        ModificarMovimientoInputDTO(cuenta.hogar_id, sistema, m.id, {"categoria_id": None})
    )
    creado = EventoPendiente.objects.get(tipo="movimiento.creado")
    sin_categoria = EventoPendiente.objects.get(tipo="movimiento.actualizado")

    Verifier("gastos-backend").message_handler(
        {
            "un movimiento con su categoría": como_lo_publica_el_relay(creado),
            "un movimiento sin categoría": como_lo_publica_el_relay(sin_categoria),
        }
    ).add_source(PACTS / "estadisticas-gastos-backend.json").verify()
