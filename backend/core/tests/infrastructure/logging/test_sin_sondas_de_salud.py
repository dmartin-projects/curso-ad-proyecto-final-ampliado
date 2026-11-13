import logging

import pytest

from core.infrastructure.logging.sin_sondas_de_salud import SinSondasDeSalud


@pytest.mark.parametrize(
    ("mensaje", "se_ve"),
    [
        ('"GET /health/ready/ HTTP/1.1" 200 15', False),  # runserver (django.server)
        ("HTTP GET /health/live/ 200 [0.01, 172.18.0.1:4471]", False),  # Daphne (django.channels.server)
        ('172.18.0.1:4471 - "GET /health/ready/ HTTP/1.1" 200', False),  # uvicorn.access (producción)
        ('172.18.0.1:4471 - "GET /health/ready/ HTTP/1.1" 503', True),  # la sonda falla: eso sí
        ('"GET /api/v1/hogares/ HTTP/1.1" 200 812', True),  # el resto, como siempre
    ],
)
def test_las_sondas_que_van_bien_no_llenan_los_access_logs(mensaje, se_ve):
    registro = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, mensaje, None, None)
    assert SinSondasDeSalud().filter(registro) is se_ve


@pytest.mark.parametrize("nombre", ["django.server", "django.channels.server", "uvicorn.access", "gunicorn.access"])
def test_los_access_logs_siguen_escribiendo(nombre):
    """dictConfig quita los handlers de los loggers que declara: sin el suyo, el access log se perdería entero."""
    logger = logging.getLogger(nombre)
    assert logger.handlers and not logger.propagate
    assert any(isinstance(f, SinSondasDeSalud) for f in logger.filters)
