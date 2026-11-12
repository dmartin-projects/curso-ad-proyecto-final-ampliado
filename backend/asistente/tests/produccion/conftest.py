"""El modelo falso de la API del chat (módulo 97), para los tests del 107, y una clave cualquiera."""

import pytest

from asistente.tests.infrastructure.api.v1.conftest import llm  # noqa: F401


@pytest.fixture(autouse=True)
def con_clave(settings):
    """Ninguna llamada sale (no hay modelo real): estos tests van de los OTROS motivos (apagado, sin modelos). El de la
    clave que falta la vacía él mismo."""
    settings.ASISTENTE_API_KEY = "clave"
