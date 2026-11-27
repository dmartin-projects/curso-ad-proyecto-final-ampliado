"""Módulo 100, ejercicio 1: indexar_ayuda --exigir-vectores, un error si se ha indexado sin modelo de embeddings."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from asistente.infrastructure import container
from asistente.infrastructure.database.repositories.indice_de_ayuda_pg import IndiceDeAyudaPG
from asistente.tests.fakes.embeddings_fake import EmbeddingsFake

pytestmark = pytest.mark.django_db


def test_sin_modelo_indexa_igual_pero_falla():
    with pytest.raises(CommandError, match="sin vectores"):
        call_command("indexar_ayuda", "--exigir-vectores", stdout=StringIO())
    assert IndiceDeAyudaPG().huellas()  # el índice está al día: la búsqueda por texto funciona


def test_con_modelo_no_falla(monkeypatch):
    monkeypatch.setattr(container, "embeddings", lambda descargar=False: EmbeddingsFake())
    salida = StringIO()
    call_command("indexar_ayuda", "--exigir-vectores", stdout=salida)
    assert "con fake-384" in salida.getvalue()
