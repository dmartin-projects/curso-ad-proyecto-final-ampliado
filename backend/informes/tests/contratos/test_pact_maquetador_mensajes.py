"""Los contratos de la cola del maquetador, con Pact de mensajes (módulo 122): consumer-driven en las dos direcciones.

- Django CONSUME las respuestas (InformeMaquetado, MaquetacionFallida): este test dice qué necesita de cada una, lo
  comprueba con el mapper DE VERDAD (informes/infrastructure/cola/mensajes.py) y escribe
  contratos/pacts/gastos-backend-maquetador.json. Lo verifica el maquetador
  (maquetador/tests/contratos/test_pact_mensajes.py) con lo que publica de verdad.
- Django PRODUCE los encargos: el contrato lo escribe el maquetador (contratos/pacts/maquetador-gastos-backend.json) y
  aquí se verifica con el encargo que sale de verdad del outbox (mensajes.encargo).

Lo que no cubre un Pact de mensajes: el transporte (colas, permisos, user_id). Eso lo prueban los tests contra RabbitMQ
(eventos/tests/infrastructure/rabbitmq/) y el documento AsyncAPI (contratos/asyncapi/maquetador.yaml) lo describe."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pact import Pact, Verifier, match

from core.domain.vo.mes import Mes
from informes.domain.read_models.datos_del_informe import (
    CategoriaDelInforme,
    DatosDelInforme,
    MovimientoDelInforme,
    ResumenDelInforme,
)
from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion, Entrega
from informes.infrastructure.cola import mensajes

PACTS = Path(__file__).parents[4] / "contratos" / "pacts"
UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
TRABAJO = "6f1c2a7e-2b9d-4c3e-9a51-0d6c1b2e3f40"


def test_las_respuestas_que_django_sabe_leer():
    pact = Pact("gastos-backend", "maquetador").with_specification("V4")
    (
        pact.upon_receiving("un informe maquetado", "Async")
        .with_body(
            {
                "trabajoId": match.regex(TRABAJO, regex=UUID),
                "clave": match.regex(f"informes/1/2026-10-{uuid.UUID(TRABAJO).hex}.pdf", regex=r"^informes/.+\.pdf$"),
                "tamano": match.regex("11962", regex=r"^[0-9]+$"),  # int64 en ProtoJSON: texto
                "sha256": match.regex("a" * 64, regex=r"^[0-9a-f]{64}$"),
            },
            "application/json",
        )
        .with_metadata({"type": mensajes.MAQUETADO, "correlation_id": TRABAJO})
    )
    (
        pact.upon_receiving("una maquetación fallida", "Async")
        .with_body(
            {"trabajoId": match.regex(TRABAJO, regex=UUID), "motivo": match.str("Color 'red': tiene que ser #rrggbb")},
            "application/json",
        )
        .with_metadata({"type": mensajes.FALLIDA, "correlation_id": TRABAJO})
    )
    leidas = []

    def manejar(cuerpo, metadatos):
        leidas.append(mensajes.respuesta(metadatos["type"], cuerpo, metadatos["correlation_id"]))

    pact.verify(manejar, "Async")
    pact.write_file(PACTS, overwrite=True)
    buena, mala = sorted(leidas, key=lambda r: not r.maquetado)
    assert buena.maquetado and buena.tamano == 11962 and len(buena.sha256) == 64
    assert not mala.maquetado and not mala.reintentable  # sin el campo: false


def _encargo() -> bytes:
    """El encargo tal como sale del outbox: el mismo mapper que EncargosPorOutbox."""
    oct_ = Mes(2026, 10).inicio
    resumen = ResumenDelInforme(
        oct_, Decimal("1254.50"), Decimal("2000"), Decimal("745.50"), Decimal("12.25"),
        (CategoriaDelInforme("Comida", "#1e88e5", Decimal("1234.50"), Decimal("98.4")),), (),
    )  # fmt: skip
    datos = DatosDelInforme("Casa", resumen, (MovimientoDelInforme(oct_, "Pan", "Común", Decimal("-2.5"), None),))
    ahora = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
    entrega = Entrega(
        "https://gastos.s3.eu-west-1.amazonaws.com/informes/1/x.pdf?X-Amz-Signature=f", "informes/1/x.pdf"
    )
    cuerpo, _ = mensajes.encargo(EncargoDeMaquetacion(TRABAJO, 1, datos, ahora, entrega, ahora + timedelta(minutes=10)))
    return json.dumps(cuerpo).encode()


def test_los_encargos_que_produce_django_son_los_que_espera_el_maquetador():
    contrato = PACTS / "maquetador-gastos-backend.json"
    if not contrato.is_file():
        pytest.fail(f"Falta {contrato}: lo escribe maquetador/tests/contratos/test_pact_mensajes.py")
    verificador = (
        Verifier("gastos-backend")
        .message_handler(
            {
                "un encargo de informe": {
                    "contents": _encargo(),
                    "metadata": {"type": mensajes.ENCARGO, "correlation_id": TRABAJO, "x-version-esquema": "2"},
                    "content_type": "application/json",
                }
            }
        )
        .add_source(contrato)
    )
    verificador.verify()
