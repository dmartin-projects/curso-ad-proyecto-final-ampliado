# core/management/commands/generar_clave_jwt.py — la clave con la que Django firma los JWT de la SPA (módulo 85)
from django.core.management import BaseCommand

from core.infrastructure.security.claves_jwt import nueva_clave_privada, publica_de


def una_linea(pem: str) -> str:
    # En una sola línea, con \n: así cabe en un .env y en SOPS; los ajustes la leen con env.str(multiline=True)
    return pem.strip().replace("\n", "\\n")


class Command(BaseCommand):
    help = "Escribe JWT_PRIVATE_KEY=… (para backend/.env o los secretos) y, aparte, la pública para estadísticas."

    def handle(self, **opciones):
        privada = nueva_clave_privada()
        self.stdout.write(f'JWT_PRIVATE_KEY="{una_linea(privada)}"')
        # por stderr: con `>> .env` la privada va al .env de Django y la pública queda en pantalla
        self.stderr.write(f'# para estadisticas/.env:\nJWT_PUBLIC_KEY="{una_linea(publica_de(privada))}"')
