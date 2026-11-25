# core/management/commands/token_de_servicio.py — un token de servicio de gastos-backend, para probar a mano (módulo 119)
#
#   TOKEN=$(uv run python manage.py token_de_servicio https://maquetador.gastos.internal maquetador:maquetar)
#   grpcurl -plaintext -H "authorization: Bearer $TOKEN" maquetador:50051 list
# Lo pide como lo pide Django (ITokenDeServicio: private_key_jwt al token endpoint de OAUTH_TOKEN_URL_INTERNA, con
# runserver arrancado). Por stdout solo el token (para $(…)); por stderr, sus claims, sin la firma.
import json

import jwt
from django.core.management import BaseCommand, CommandError

from core.domain.exceptions.dominio_exception import DominioException
from core.infrastructure.identidad.fabrica import tokens_de_servicio


class Command(BaseCommand):
    help = "Pide un token de servicio de gastos-backend para una audiencia (y unos scopes) y lo escribe."

    def add_arguments(self, parser):
        parser.add_argument("audiencia", help="el resource: https://maquetador.gastos.internal…")
        parser.add_argument("scopes", nargs="+", help="maquetador:maquetar, estadisticas:informes…")

    def handle(self, audiencia, scopes, **opciones):
        try:
            token = tokens_de_servicio().token(audiencia, frozenset(scopes))
        except DominioException as e:
            raise CommandError(e.mensaje + (f" ({e.args[0]})" if e.args and e.args[0] != e.mensaje else "")) from e
        self.stdout.write(token)
        claims = jwt.decode(token, options={"verify_signature": False})
        self.stderr.write(json.dumps({"cabecera": jwt.get_unverified_header(token), "claims": claims}, indent=2))
