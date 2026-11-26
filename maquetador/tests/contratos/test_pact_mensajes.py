"""Los contratos de la cola, del lado del maquetador (módulo 122), con Pact de mensajes.

- El maquetador CONSUME los encargos: dice qué necesita de uno, lo lee con el mapper DE VERDAD
  (infrastructure/cola/mensajes.py) y escribe contratos/pacts/maquetador-gastos-backend.json, que Django verifica
  (backend/informes/tests/contratos/test_pact_maquetador_mensajes.py).
- PRODUCE las respuestas: aquí se verifica contratos/pacts/gastos-backend-maquetador.json (lo escribió Django) con lo
  que publica de verdad (mensajes.maquetado y mensajes.fallida)."""

import json
from pathlib import Path

from pact import Pact, Verifier, match

from maquetador.application.atender_encargo_use_case.dtos.entregado_output_dto import EntregadoOutputDTO
from maquetador.infrastructure.cola import mensajes

PACTS = Path(__file__).parents[3] / "contratos" / "pacts"
UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
TRABAJO = "6f1c2a7e-2b9d-4c3e-9a51-0d6c1b2e3f40"
DEC = r"^-?[0-9]+(\.[0-9]+)?$"
INSTANTE = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$"


def _decimal(ejemplo):
    return {"valor": match.regex(ejemplo, regex=DEC)}


def _fecha():
    return {"anio": match.int(2026), "mes": match.int(10), "dia": match.int(1)}


def test_los_encargos_que_el_maquetador_sabe_atender():
    pact = Pact("maquetador", "gastos-backend").with_specification("V4")
    (
        pact.upon_receiving("un encargo de informe", "Async")
        .with_body(
            {
                "trabajoId": match.regex(TRABAJO, regex=UUID),
                "peticion": {
                    "datos": {
                        "hogar": match.str("Casa"),
                        "resumen": {
                            "mes": _fecha(),
                            "gastos": _decimal("1254.50"),
                            "ingresos": _decimal("2000"),
                            "balance": _decimal("745.50"),
                            "porCategoria": match.each_like(
                                {
                                    "nombre": match.str("Comida"),
                                    "color": match.regex("#1e88e5", regex=r"^#[0-9a-f]{6}$"),
                                    "total": _decimal("1234.50"),
                                    "porcentaje": _decimal("98.4"),
                                }
                            ),
                        },
                        "movimientos": match.each_like(
                            {
                                "fecha": _fecha(),
                                "concepto": match.str("Pan"),
                                "cuenta": match.str("Común"),
                                "importe": _decimal("-2.5"),
                            }
                        ),
                    }
                },
                "generadoEn": match.regex("2026-11-01T06:00:00Z", regex=INSTANTE),
                "atenderAntesDe": match.regex("2026-11-01T06:10:00Z", regex=INSTANTE),  # ejercicio 3: versión 2
                "entrega": {
                    "url": match.regex(
                        "https://gastos.s3.eu-west-1.amazonaws.com/informes/1/x.pdf?X-Amz-Signature=f",
                        regex=r"^https?://.+",
                    ),
                    "clave": match.regex("informes/1/x.pdf", regex=r"^informes/.+\.pdf$"),
                },
            },
            "application/json",
        )
        .with_metadata({"type": mensajes.ENCARGO, "correlation_id": TRABAJO, "x-version-esquema": "2"})
    )
    leidos = []

    def manejar(cuerpo, metadatos):
        encargo = mensajes.leer_encargo(cuerpo, metadatos["correlation_id"])
        # (Pact devuelve el "2" de los metadatos como número: el consumidor de verdad lo lee con str() igual)
        assert mensajes.caduca(encargo, str(metadatos["x-version-esquema"]), {}) is not None
        leidos.append(mensajes.a_atender(encargo))

    pact.verify(manejar, "Async")
    pact.write_file(PACTS, overwrite=True)
    [entrada] = leidos
    assert entrada.trabajo_id == TRABAJO and entrada.maquetar.momento is not None and entrada.clave.endswith(".pdf")


def test_las_respuestas_que_publica_son_las_que_lee_django():
    entregado = EntregadoOutputDTO(
        trabajo_id=TRABAJO,
        clave="informes/1/2026-10-6f1c2a7e2b9d4c3e9a510d6c1b2e3f40.pdf",
        tamano=11962,
        sha256="b" * 64,
    )
    metadatos = {"correlation_id": TRABAJO}
    Verifier("maquetador").message_handler(
        {
            "un informe maquetado": {
                "contents": mensajes.maquetado(entregado),
                "metadata": metadatos | {"type": mensajes.MAQUETADO},
                "content_type": "application/json",
            },
            "una maquetación fallida": {
                "contents": mensajes.fallida(TRABAJO, "Color 'red': tiene que ser #rrggbb", reintentable=False),
                "metadata": metadatos | {"type": mensajes.FALLIDA},
                "content_type": "application/json",
            },
        }
    ).add_source(PACTS / "gastos-backend-maquetador.json").verify()
    assert json.loads(mensajes.maquetado(entregado))["tamano"] == "11962"
