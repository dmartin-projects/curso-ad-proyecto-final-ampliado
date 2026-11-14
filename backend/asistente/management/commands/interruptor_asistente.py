# asistente/management/commands/interruptor_asistente.py — apagar el asistente sin reiniciar (ejercicio 1 del 107)
"""manage.py interruptor_asistente apagar [--motivo "…"] [--minutos 30] | encender | estado

Lo ven a la vez todos los procesos (web, workers) sin reiniciar nada. En la base de datos, no en Redis (con
`allkeys-lru`, Redis puede borrar la clave; y un reinicio o un vaciado lo encenderían).

SIN caducidad por defecto: el caso de uso es un incidente (una inyección nueva, un gasto que se dispara), y volver a
exponerse a los 30 minutos sin que nadie lo decida es peor que olvidarse de encenderlo. Para no olvidarse está la
alerta "El asistente no está disponible" (Grafana, motivo "apagado"), que sigue avisando mientras dure. `--minutos`,
para un mantenimiento con fin conocido. ASISTENTE_ACTIVO=false (el entorno) sigue mandando por encima de todo."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from asistente.infrastructure.database.apagado import apagado_en_vigor
from asistente.infrastructure.database.models.apagado_model import Apagado


class Command(BaseCommand):
    help = "Apaga el asistente (sin reiniciar) hasta que se encienda, lo enciende o dice cómo está."

    def add_arguments(self, parser):
        parser.add_argument("accion", choices=["apagar", "encender", "estado"])
        parser.add_argument(
            "--minutos", type=int, help="Solo para un mantenimiento: se enciende solo pasado ese tiempo"
        )
        parser.add_argument("--motivo", default="", help="Para quien lo vea después (el estado lo enseña)")

    def handle(self, *args, accion, minutos, motivo, **options):
        if accion == "apagar":
            ahora = timezone.now()
            hasta = ahora + timedelta(minutes=minutos) if minutos else None
            Apagado.objects.update_or_create(pk=1, defaults={"desde": ahora, "hasta": hasta, "motivo": motivo})
            fin = f"hasta {hasta:%H:%M} UTC" if hasta else "hasta que alguien lo encienda"
            self.stdout.write(f"Asistente apagado {fin}. Encenderlo: manage.py interruptor_asistente encender")
        elif accion == "encender":
            Apagado.objects.filter(pk=1).delete()
            self.stdout.write("Asistente encendido (si ASISTENTE_ACTIVO lo permite).")
        elif a := apagado_en_vigor():
            fin = f"hasta {a.hasta:%Y-%m-%d %H:%M} UTC" if a.hasta else "sin fin"
            self.stdout.write(f"Apagado desde {a.desde:%Y-%m-%d %H:%M} UTC, {fin}. {a.motivo}".rstrip())
        else:
            self.stdout.write("Sin apagado.")
