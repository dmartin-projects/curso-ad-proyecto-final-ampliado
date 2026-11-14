# asistente/infrastructure/tarifas/comprobar_precios.py — un system check de Django (revisión del módulo 98)
"""Un modelo sin precio en ASISTENTE_PRECIOS apunta su consumo con coste NULL, y la cuota mensual del hogar es la suma
de los costes: lo gastado con él no contaría para el límite en dólares. Pasa en cuanto se añade un modelo de reserva o
se cambia el principal sin tocar la tabla. Mejor que no arranque (`manage.py check`, `migrate`, `runserver`) que
descubrirlo en una factura."""

from django.conf import settings
from django.core import checks


@checks.register()
def modelos_con_precio(app_configs=None, **kwargs):
    modelos = [settings.ASISTENTE_MODELO, *settings.ASISTENTE_MODELOS_RESERVA, settings.ASISTENTE_MODELO_AUXILIAR]
    return [
        checks.Error(
            f"El modelo {m} no tiene precio en ASISTENTE_PRECIOS.",
            hint="Añade sus dólares por millón de tokens (entrada, salida, caché): sin ellos, lo que gasta no cuenta "
            "para la cuota mensual del hogar.",
            id="asistente.E001",
        )
        for m in dict.fromkeys(modelos)  # sin repetir, en su orden
        if m and m not in settings.ASISTENTE_PRECIOS
    ]
