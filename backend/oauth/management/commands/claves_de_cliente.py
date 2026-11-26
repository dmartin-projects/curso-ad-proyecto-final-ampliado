# oauth/management/commands/claves_de_cliente.py — las claves públicas de un cliente de servicio, y su rotación sin
# cortes (ejercicio 2 del módulo 119; los pasos, en docs/runbook.md)
#
#   manage.py claves_de_cliente gastos-backend                        # los kids que tiene
#   manage.py claves_de_cliente gastos-backend --anadir nueva.jwks.json
#   manage.py claves_de_cliente gastos-backend --retirar=<kid viejo>   (con «=»: un kid puede empezar por «-»)
import json

from django.core.management import BaseCommand, CommandError

from core.domain.exceptions.dominio_exception import DominioException
from oauth.application.cambiar_claves_de_cliente_use_case.dtos.cambiar_claves_de_cliente_input_dto import (
    CambiarClavesDeClienteInputDTO,
)
from oauth.infrastructure import container


class Command(BaseCommand):
    help = "Lista, añade o retira las claves públicas (private_key_jwt) de un cliente de servicio."

    def add_arguments(self, parser):
        parser.add_argument("client_id")
        parser.add_argument(
            "--anadir", metavar="ARCHIVO", help="un JWKS con la clave nueva (generar_clave_de_servicio)"
        )
        parser.add_argument("--retirar", metavar="KID", help="la clave que ya no firma")

    def handle(self, client_id, anadir, retirar, **opciones):
        try:
            nuevas = json.loads(open(anadir, encoding="utf-8").read()) if anadir else None
        except (OSError, ValueError) as e:
            raise CommandError(f"--anadir {anadir}: {e}") from e
        try:
            kids = container.cambiar_claves_de_cliente().ejecutar(
                CambiarClavesDeClienteInputDTO(client_id, anadir=nuevas, retirar=retirar)
            )
        except DominioException as e:
            raise CommandError(e.mensaje) from e
        self.stdout.write("\n".join(kids))
