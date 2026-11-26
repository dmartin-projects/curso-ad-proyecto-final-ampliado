"""Ejercicio 2 del 124: el contrato de los eventos de Kafka (gastos.movimientos) con Pact de mensajes.

Estadísticas CONSUME los eventos: dice qué necesita de cada mensaje (el cuerpo, la clave y las cabeceras), lo lee con
el intérprete DE VERDAD (domain/services/interpretacion.py) y escribe contratos/pacts/estadisticas-gastos-backend.json.
Lo verifica Django con los mensajes que salen de verdad de su outbox
(backend/eventos/tests/contratos/test_pact_eventos_kafka.py).

Pide solo lo que lee (lector tolerante): Django puede añadir campos sin romper el contrato, y quitar o cambiar uno de
estos sí lo rompe. La clave del mensaje (el id del movimiento, que también decide la partición) va en los metadatos
como `clave`; las cabeceras de Kafka, como el resto de metadatos. La cabecera `tipo` (movimiento.creado,
movimiento.actualizado) no está: estadísticas no la lee (le bastan el cuerpo y la versión), así que no es contrato."""

from decimal import Decimal
from pathlib import Path

from pact import Pact, match

from estadisticas.domain.enums.topic import Topic
from estadisticas.domain.events.movimiento_guardado_event import MovimientoGuardadoEvent
from estadisticas.domain.services.interpretacion import interpretar

PACTS = Path(__file__).parents[3] / "contratos" / "pacts"
ENTERO = r"^[0-9]+$"
CUERPO = {
    "hogar_id": match.int(1),
    "cuenta_id": match.int(3),
    "fecha": match.regex("2026-10-21", regex=r"^\d{4}-\d{2}-\d{2}$"),
    "importe": match.regex("-12.50", regex=r"^-?[0-9]+(\.[0-9]+)?$"),  # texto: un float perdería céntimos
    "categoria_id": match.int(4),
    "comercio_id": None,  # el campo tiene que venir (lo lee); con un comercio reconocido, un entero
    "origen": match.str("manual"),
    "revisado": match.bool(True),
}
METADATOS = {
    "clave": match.regex("42", regex=ENTERO),
    "version": match.regex("7", regex=ENTERO),  # el id del outbox: ordena las versiones de un movimiento
    "esquema": "1",
}


def test_los_movimientos_que_estadisticas_sabe_aplicar():
    pact = Pact("estadisticas", "gastos-backend").with_specification("V4")
    for descripcion, cambios in (
        ("un movimiento con su categoría", {}),
        ("un movimiento sin categoría", {"categoria_id": None}),
    ):
        pact.upon_receiving(descripcion, "Async").with_body(CUERPO | cambios, "application/json").with_metadata(
            METADATOS
        )
    leidos = []

    def manejar(valor, metadatos):
        cabeceras = {k: str(v) for k, v in metadatos.items() if k != "clave"}
        datos = valor if isinstance(valor, bytes) else str(valor).encode()
        leidos.append(interpretar(Topic.MOVIMIENTOS, str(metadatos["clave"]), datos, cabeceras))

    pact.verify(manejar, "Async")
    pact.write_file(PACTS, overwrite=True)
    assert len(leidos) == 2 and all(isinstance(e, MovimientoGuardadoEvent) for e in leidos)
    con, sin = sorted(leidos, key=lambda e: e.movimiento.categoria_id is None)
    assert con.movimiento.importe == Decimal("-12.50") and con.movimiento.version == 7 and con.movimiento.id == 42
    assert sin.movimiento.categoria_id is None
