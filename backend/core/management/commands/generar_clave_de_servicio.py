# core/management/commands/generar_clave_de_servicio.py — la clave de gastos-backend para private_key_jwt (módulo 119)
import json

from django.core.management import BaseCommand

from core.infrastructure.identidad.claves_de_servicio import jwk_publica, nueva_clave_de_servicio


class Command(BaseCommand):
    help = (
        "Escribe GASTOS_BACKEND_CLAVE_OAUTH=… (la privada, para el .env o los secretos) y guarda la pública en un JWKS "
        "para registrarla en el servidor (crear_cliente_oauth --jwks, o claves_de_cliente --anadir al rotarla)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--jwks", required=True, metavar="ARCHIVO", help="dónde escribir la pública (un JWKS)")

    def handle(self, jwks, **opciones):
        privada = nueva_clave_de_servicio()
        publica = jwk_publica(privada)
        with open(jwks, "w", encoding="utf-8") as archivo:
            json.dump({"keys": [publica]}, archivo, indent=2)
        # En una sola línea, con \n: así cabe en un .env y en SOPS; los ajustes la leen con env.str(multiline=True)
        self.stdout.write('GASTOS_BACKEND_CLAVE_OAUTH="' + privada.strip().replace("\n", "\\n") + '"')
        self.stderr.write(f"# la pública (kid {publica['kid']}), en {jwks}")
