# asistente/management/commands/valoraciones.py — la señal de producción, para el personal (módulo 103)
"""manage.py valoraciones [--dias 7] [--pendientes 20]   👍 y 👎 por versión del prompt, y la cola de 👎
manage.py valoraciones --caso ID                           el borrador de un caso del golden set con ese 👎
manage.py valoraciones --revisar ID caso|descartada        sacarlo de la cola

Un 👎 es una pista, no un caso: la pregunta es de un hogar real. El borrador lleva la pregunta y lo que hizo el agente;
quien lo revisa la reescribe sobre la casa de los tests (fakes/casa.py), con sus cifras, y la añade a golden.yaml. En
el golden set no entra NUNCA un dato de una persona: es un archivo del repositorio, y los cassettes también."""

import getpass
import logging
import os
import re
import unicodedata

import yaml
from django.core.management.base import BaseCommand, CommandError

from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_input_dto import (
    InformeDeValoracionesInputDTO,
)
from asistente.application.revisar_valoracion_use_case.dtos.revisar_valoracion_input_dto import (
    RevisarValoracionInputDTO,
)
from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion
from asistente.domain.read_models.valoracion_pendiente import ValoracionPendiente
from asistente.infrastructure import container
from core.domain.exceptions.dominio_exception import DominioException

logger = logging.getLogger(__name__)
TODA_LA_COLA = 1000  # la cola de 👎 sin revisar: decenas, no miles (si son miles, el problema es otro)


class Command(BaseCommand):
    help = "Las valoraciones del asistente: por versión del prompt, la cola de 👎 y su paso al golden set."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=7)
        parser.add_argument("--pendientes", type=int, default=20)
        parser.add_argument("--caso", type=int, metavar="ID", help="El borrador de un caso con ese 👎")
        parser.add_argument("--revisar", nargs=2, metavar=("ID", "ESTADO"), help="ESTADO: caso o descartada")

    def handle(self, *args, **o):
        # Auditoría: la cola enseña preguntas y respuestas de hogares de verdad. Quién la ha mirado y qué, sin el
        # contenido (la línea va a los logs, que se guardan más tiempo y los lee más gente)
        logger.info(
            "Valoraciones consultadas",
            extra={
                "quien": os.environ.get("SUDO_USER") or getpass.getuser(),
                "caso": o["caso"],
                "revisar": o["revisar"],
            },
        )
        if o["revisar"]:
            return self._revisar(*o["revisar"])
        if o["caso"] is not None:
            pendiente = next((p for p in self._informe(o["dias"], TODA_LA_COLA).pendientes if p.id == o["caso"]), None)
            if pendiente is None:
                raise CommandError(f"No hay ningún 👎 pendiente con id {o['caso']}.")
            self.stdout.write(borrador(pendiente), ending="")
            return
        informe = self._informe(o["dias"], o["pendientes"])
        self.stdout.write(f"Últimos {o['dias']} días, por versión del prompt:")
        for v in informe.por_version:
            self.stdout.write(
                f"  {v.prompt or '(desconocida)':<12} 👍 {v.bien:>4}  👎 {v.mal:>4}  ({v.proporcion_mal:.0%} 👎)"
            )
        if not informe.por_version:
            self.stdout.write("  (ninguna)")
        self.stdout.write(f"\n👎 sin revisar ({len(informe.pendientes)}):")
        for p in informe.pendientes:
            self.stdout.write(
                f"  #{p.id} · {p.creada:%Y-%m-%d} · prompt {p.prompt or '?'} · {p.vueltas} vueltas · "
                f"tools: {', '.join(p.tools) or '(ninguna)'}\n"
                f"    P: {_corto(p.pregunta)}\n    R: {_corto(p.respuesta)}"
                + (f"\n    💬 {_corto(p.comentario)}" if p.comentario else "")
            )

    def _informe(self, dias: int, pendientes: int):
        try:
            return container.informe_de_valoraciones().ejecutar(InformeDeValoracionesInputDTO(dias, pendientes))
        except ValueError as e:
            raise CommandError(str(e)) from e

    def _revisar(self, valoracion_id: str, estado: str) -> None:
        if not valoracion_id.isdigit() or estado not in ("caso", "descartada"):
            raise CommandError("Uso: --revisar ID caso|descartada")
        try:
            entrada = RevisarValoracionInputDTO(int(valoracion_id), EstadoDeValoracion(estado))
            container.revisar_valoracion().ejecutar(entrada)
        except DominioException as e:
            raise CommandError(e.mensaje) from e
        self.stdout.write(f"#{valoracion_id}: {estado}.")


def borrador(p: ValoracionPendiente) -> str:
    """Un caso de golden.yaml para EMPEZAR: la trayectoria que hubo, como comentario (la buena puede ser otra), y lo
    que falta por escribir marcado con «REESCRIBIR»."""
    caso = {
        "id": _slug(p.pregunta) or f"valoracion-{p.id}",
        "categoria": "REESCRIBIR (cifras, comparar, buscar, prevision, honestidad, accion…)",
        "pregunta": f"REESCRIBIR sobre la casa de los tests: {p.pregunta}",
        "rubrica": f"REESCRIBIR qué es una buena respuesta. Lo que dijo la persona: {p.comentario or '(sin comentario)'}",
    }
    cabecera = (
        f"# Del 👎 #{p.id} ({p.creada:%Y-%m-%d}, prompt {p.prompt or '?'}). Trayectoria que hubo: "
        f"{', '.join(p.tools) or 'ninguna tool'} en {p.vueltas} vueltas.\n"
        f"# Lo que contestó: {_corto(p.respuesta, 300)}\n"
        "# Añade los graders que lo habrían parado (cifras, tools, prohibidas, no_contiene…), graba sus cassettes y\n"
        f"# después: manage.py valoraciones --revisar {p.id} caso\n"
    )
    return cabecera + yaml.safe_dump([caso], allow_unicode=True, sort_keys=False, width=110)


def _corto(texto: str, n: int = 140) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def _slug(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", sin_tildes.lower())[:5])
