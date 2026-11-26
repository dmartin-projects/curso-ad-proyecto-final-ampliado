# oauth/management/commands/crear_cliente_oauth.py — registrar una aplicación cliente (módulos 90, 119 y 123)
#
# Módulo 119, el cliente de Django para llamar a los otros servicios (sin secreto: private_key_jwt):
#   manage.py generar_clave_de_servicio --jwks gastos-backend.jwks.json      (la privada, a GASTOS_BACKEND_CLAVE_OAUTH)
#   manage.py crear_cliente_oauth "Gastos (backend)" --tipo servicio --client-id gastos-backend \
#     --scopes "maquetador:maquetar estadisticas:informes" \
#     --audiencia https://maquetador.gastos.internal=maquetador:maquetar \
#     --audiencia https://estadisticas.gastos.internal=estadisticas:informes --jwks gastos-backend.jwks.json \
#     --intercambio https://estadisticas.gastos.internal=gastos:leer       (módulo 123: la vista previa, en nombre de
#                                                                           la persona que la pide)
import json
import sys

from django.core.management import BaseCommand, CommandError

from core.domain.exceptions.dominio_exception import DominioException
from oauth.application.registrar_cliente_use_case.dtos.registrar_cliente_input_dto import RegistrarClienteInputDTO
from oauth.domain.enums.tipo_cliente import TipoCliente
from oauth.infrastructure import container


class Command(BaseCommand):
    help = "Registra una aplicación que podrá pedir tokens a Gastos (authorization code + PKCE, o client credentials)."

    def add_arguments(self, parser):
        parser.add_argument("nombre", help="el que verá el usuario en la pantalla de consentimiento")
        parser.add_argument("--tipo", choices=[t.value for t in TipoCliente], required=True)
        parser.add_argument("--scopes", required=True, help='separados por espacios: "openid email gastos:leer"')
        parser.add_argument("--redirect-uri", action="append", default=[], dest="redirect_uris")
        parser.add_argument("--client-id", help="fijo (una app nativa conocida, como gastos-cli); si no, aleatorio")
        parser.add_argument(
            "--audiencia",
            action="append",
            default=[],
            dest="audiencias",
            metavar="URL=SCOPE[,SCOPE…]",
            help="módulo 119, servicios: un resource que puede pedir y sus scopes (se repite por cada servicio)",
        )
        parser.add_argument(
            "--intercambio",
            action="append",
            default=[],
            dest="intercambios",
            metavar="URL=SCOPE[,SCOPE…]",
            help="módulo 123, servicios: un servicio para el que puede pedir tokens en nombre de una persona (token "
            "exchange) y con qué scopes de la API; se repite",
        )
        parser.add_argument(
            "--jwks",
            metavar="ARCHIVO",
            help="módulo 119, servicios: sus claves públicas (private_key_jwt); - lee stdin",
        )

    def handle(self, nombre, tipo, scopes, redirect_uris, client_id, audiencias, intercambios, jwks, **opciones):
        entrada = RegistrarClienteInputDTO(
            nombre,
            TipoCliente(tipo),
            frozenset(scopes.split()),
            tuple(redirect_uris),
            client_id,
            audiencias=_audiencias(audiencias),
            jwks=_jwks(jwks),
            intercambios=_audiencias(intercambios, opcion="--intercambio"),
        )
        try:
            credenciales = container.registrar_cliente().ejecutar(entrada)
        except DominioException as e:
            raise CommandError(e.mensaje) from e
        self.stdout.write(f"client_id: {credenciales.client_id}")
        if credenciales.client_secret:
            self.stdout.write(f"client_secret: {credenciales.client_secret}")
            self.stdout.write(self.style.WARNING("Guárdalo ahora: solo se guarda su hash y no se puede volver a ver."))


def _audiencias(valores: list[str], opcion="--audiencia") -> dict[str, frozenset[str]]:
    audiencias = {}
    for valor in valores:
        url, signo, scopes = valor.partition("=")
        if not signo or not scopes:
            raise CommandError(f"{opcion} {valor!r}: URL=scope[,scope…]")
        audiencias[url] = frozenset(scopes.split(","))
    return audiencias


def _jwks(archivo: str | None) -> dict | None:
    if archivo is None:
        return None
    try:
        texto = sys.stdin.read() if archivo == "-" else open(archivo, encoding="utf-8").read()
        return json.loads(texto)
    except (OSError, ValueError) as e:
        raise CommandError(f"--jwks {archivo}: {e}") from e
