"""Ejercicio 3 del 100: evaluar_ayuda mide también las preguntas que la ayuda no contesta (solo con el modelo)."""

from io import StringIO

import pytest
from django.core.management import call_command

from asistente.application.ayuda.buscador_de_ayuda import BuscadorDeAyuda
from asistente.infrastructure.database.repositories.indice_de_ayuda_pg import IndiceDeAyudaPG
from asistente.management.commands import evaluar_ayuda

pytestmark = pytest.mark.django_db


@pytest.fixture
def sin_groq(monkeypatch):
    """El buscador del chat, sin modelo y con el índice vacío: ninguna pregunta trae pasajes."""
    monkeypatch.setattr(
        evaluar_ayuda.container,
        "buscador_de_ayuda",
        lambda: BuscadorDeAyuda(indice=IndiceDeAyudaPG(), embeddings=None, llm=None),
    )


def test_con_el_modelo_mide_tambien_las_preguntas_sin_respuesta(sin_groq):
    salida = StringIO()
    call_command("evaluar_ayuda", stdout=salida)
    assert "sin respuesta en la ayuda: 5 de 5 sin pasajes" in salida.getvalue()


def test_sin_el_modelo_no_las_mide(sin_groq):
    salida = StringIO()
    call_command("evaluar_ayuda", "--sin-llm", stdout=salida)
    assert "sin respuesta en la ayuda" not in salida.getvalue()
