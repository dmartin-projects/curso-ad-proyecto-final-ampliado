"""Módulo 104: el contrato público del servidor MCP. Lo que ven los clientes está fijado en contrato_mcp.json, y un
cambio que los rompería no se escribe: se hace con una tool nueva."""

import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from asistente.domain.services.compatibilidad_de_tools import cambios_incompatibles
from asistente.management.commands import contrato_mcp

MES = {"type": "string", "description": "AAAA-MM"}
ANTES = {
    "resumen_mes": {
        "type": "object",
        "properties": {"hogar": {"type": "integer"}, "mes": MES, "limite": {"type": "integer", "maximum": 50}},
        "required": ["hogar"],
        "additionalProperties": False,
    }
}


def con(**cambios) -> dict:
    esquema = json.loads(json.dumps(ANTES["resumen_mes"]))
    for clave, valor in cambios.items():
        esquema[clave] = valor
    return {"resumen_mes": esquema}


def test_el_contrato_del_repositorio_es_el_de_hoy():
    """Si falla: has cambiado una tool que ven los clientes. Revisa el cambio y `manage.py contrato_mcp --escribir`."""
    salida = StringIO()
    call_command("contrato_mcp", stdout=salida)
    assert salida.getvalue().startswith("Contrato al día")


def test_lo_compatible_pasa():
    props = {**ANTES["resumen_mes"]["properties"], "categoria": {"type": "string"}}  # un argumento opcional nuevo
    assert cambios_incompatibles(ANTES, {**con(properties=props), "tendencia": {"type": "object"}}) == []
    mas_ancho = {**props, "limite": {"type": "integer", "maximum": 100}}
    assert cambios_incompatibles(ANTES, con(properties=mas_ancho)) == []


@pytest.mark.parametrize(
    ("despues", "problema"),
    [
        ({}, "resumen_mes: ya no existe"),
        (con(properties={"hogar": {"type": "integer"}, "mes": MES}), "el argumento 'limite' ya no existe"),
        (con(required=["hogar", "mes"]), "'mes' es obligatorio y antes no lo era"),
        (
            con(properties={**ANTES["resumen_mes"]["properties"], "mes": {"type": "integer"}}),
            "'mes': cambia type",
        ),
        (
            con(properties={**ANTES["resumen_mes"]["properties"], "limite": {"type": "integer", "maximum": 10}}),
            "'limite': maximum más estrecho (50 → 10)",
        ),
        (
            con(properties={**ANTES["resumen_mes"]["properties"], "mes": {**MES, "enum": ["2026-09"]}}),
            "'mes': ahora solo acepta unos valores (enum)",
        ),
    ],
)
def test_lo_incompatible_se_explica(despues, problema):
    assert any(problema in p for p in cambios_incompatibles(ANTES, despues))


def test_un_cambio_incompatible_no_se_escribe(monkeypatch, tmp_path):
    publicado = tmp_path / "contrato_mcp.json"
    actual = contrato_mcp.contrato_actual()
    renombrada = [{**t, "name": "resumen_del_mes"} if t["name"] == "resumen_mes" else t for t in actual]
    publicado.write_text(json.dumps(renombrada))
    monkeypatch.setattr(contrato_mcp, "CONTRATO", publicado)
    with pytest.raises(CommandError, match="resumen_del_mes: ya no existe"):
        call_command("contrato_mcp", escribir=True)
    assert json.loads(publicado.read_text()) == renombrada  # sin tocar


def test_uno_compatible_pide_escribirlo_y_se_escribe(monkeypatch, tmp_path):
    publicado = tmp_path / "contrato_mcp.json"
    publicado.write_text(json.dumps([t for t in contrato_mcp.contrato_actual() if t["name"] != "tendencia"]))
    monkeypatch.setattr(contrato_mcp, "CONTRATO", publicado)
    with pytest.raises(CommandError, match="nuevas: tendencia"):
        call_command("contrato_mcp")
    call_command("contrato_mcp", escribir=True, stdout=StringIO())
    assert json.loads(publicado.read_text()) == contrato_mcp.contrato_actual()
