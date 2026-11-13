# core/infrastructure/logging/sin_sondas_de_salud.py — las sondas de salud fuera de los access logs (módulos 30 y 83)
import logging
import re


class SinSondasDeSalud(logging.Filter):
    """El healthcheck de Docker pide /health/ready/ cada 30 s (compose.prod.yaml): unas 2.900 líneas al día por
    contenedor que entierran las que importan. En los loggers de una línea por petición: runserver (django.server, o
    django.channels.server con Daphne), uvicorn.access y gunicorn.access. Solo se callan las que van bien (2xx): una
    sonda que responde 503 se sigue viendo. Las trazas ya las excluye DjangoInstrumentor (excluded_urls, módulo 84)."""

    SONDA = re.compile(r'"?(?:GET|HEAD) /health/\S* (?:HTTP/[\d.]+"? )?2\d\d\b')

    def filter(self, record):
        return not self.SONDA.search(record.getMessage())
