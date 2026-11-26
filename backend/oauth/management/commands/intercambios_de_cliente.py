# oauth/management/commands/intercambios_de_cliente.py — la política de token exchange de un cliente ya registrado
# (módulo 123; el paso, en docs/runbook.md)
#
#   manage.py intercambios_de_cliente gastos-backend                                         # la que tiene
#   manage.py intercambios_de_cliente gastos-backend --poner https://estadisticas.gastos.internal=gastos:leer
#   manage.py intercambios_de_cliente gastos-backend --quitar https://estadisticas.gastos.internal
from django.core.management import BaseCommand, CommandError

from core.domain.exceptions.dominio_exception import DominioException
from oauth.application.cambiar_intercambios_de_cliente_use_case.dtos.cambiar_intercambios_de_cliente_input_dto import (
    CambiarIntercambiosDeClienteInputDTO,
)
from oauth.infrastructure import container
from oauth.management.commands.crear_cliente_oauth import _audiencias


class Command(BaseCommand):
    help = "Lista, pone o quita para qué servicios puede un cliente pedir tokens en nombre de una persona."

    def add_arguments(self, parser):
        parser.add_argument("client_id")
        parser.add_argument("--poner", action="append", default=[], metavar="URL=SCOPE[,SCOPE…]")
        parser.add_argument("--quitar", action="append", default=[], metavar="URL")

    def handle(self, client_id, poner, quitar, **opciones):
        entrada = CambiarIntercambiosDeClienteInputDTO(client_id, _audiencias(poner, "--poner"), tuple(quitar))
        try:
            politica = container.cambiar_intercambios_de_cliente().ejecutar(entrada)
        except DominioException as e:
            raise CommandError(e.mensaje) from e
        for audiencia, scopes in sorted(politica.items()):
            self.stdout.write(f"{audiencia}={','.join(sorted(scopes))}")
