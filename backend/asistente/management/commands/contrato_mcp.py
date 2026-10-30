# asistente/management/commands/contrato_mcp.py — el contrato público del servidor MCP (módulo 104)
"""manage.py contrato_mcp             comprueba que las tools de hoy son las de contrato_mcp.json (lo hace el CI)
manage.py contrato_mcp --escribir  lo actualiza, si el cambio es compatible

Como schema.yml para la API REST (módulo 73): el archivo está en el repositorio y un cambio en las tools que ven los
clientes MCP aparece en el diff del pull request, donde alguien lo revisa. La diferencia: aquí no hay un cliente
generado que falle al compilar; quien se rompe es el agente de otra persona, en producción. Por eso, además, un cambio
incompatible no se escribe: se hace con una tool nueva (compatibilidad_de_tools.py)."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from asistente.domain.services.compatibilidad_de_tools import cambios_incompatibles
from asistente.infrastructure import container
from asistente.infrastructure.api.mcp.servidor_mcp import ServidorMCP

CONTRATO = Path(__file__).resolve().parents[2] / "infrastructure" / "api" / "mcp" / "contrato_mcp.json"


def contrato_actual() -> list[dict]:
    """Las declaraciones que da tools/list hoy (sin contexto ni hogares: solo se listan, no se ejecutan)."""
    servidor = ServidorMCP(tools=container.tools(), contexto=None, hogares=None)
    return [t.model_dump(by_alias=True, exclude_none=True) for t in servidor.declaraciones()]


def esquemas(contrato: list[dict]) -> dict[str, dict]:
    return {t["name"]: t["inputSchema"] for t in contrato}


class Command(BaseCommand):
    help = "Comprueba (o actualiza) el contrato público de las tools del servidor MCP."

    def add_arguments(self, parser):
        parser.add_argument("--escribir", action="store_true", help="Actualiza contrato_mcp.json si es compatible")

    def handle(self, *args, escribir, **options):
        actual = contrato_actual()
        publicado = json.loads(CONTRATO.read_text()) if CONTRATO.exists() else []
        if publicado == actual:
            self.stdout.write(f"Contrato al día: {len(actual)} tools.")
            return
        if problemas := cambios_incompatibles(esquemas(publicado), esquemas(actual)):
            raise CommandError(
                "Cambios que rompen a los clientes MCP (hazlos con una tool nueva, p. ej. nombre_v2):\n  - "
                + "\n  - ".join(problemas)
            )
        nuevas = sorted(set(esquemas(actual)) - set(esquemas(publicado)))
        if not escribir:
            raise CommandError(
                "Las tools han cambiado y contrato_mcp.json no (cambios compatibles"
                + (f"; nuevas: {', '.join(nuevas)}" if nuevas else "")
                + "). Revisa el cambio y ejecuta manage.py contrato_mcp --escribir."
            )
        CONTRATO.write_text(json.dumps(actual, ensure_ascii=False, indent=2) + "\n")
        self.stdout.write(
            f"contrato_mcp.json actualizado: {len(actual)} tools"
            + (f" (nuevas: {', '.join(nuevas)})" if nuevas else "")
            + "."
        )
