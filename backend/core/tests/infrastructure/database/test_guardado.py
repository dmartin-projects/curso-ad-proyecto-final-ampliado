"""guardar_fila (módulo 87): el UPDATE de una fila que ya no existe es el "no encontrado" del dominio, y nada más."""

import pytest
from django.db import OperationalError, connection
from django.test.utils import CaptureQueriesContext

from conftest import CategoriaFactory
from core.infrastructure.database.guardado import guardar_fila

pytestmark = pytest.mark.django_db


class _NoEncontrada(Exception):
    pass


def _borrada():
    """Una fila leída por una petición y borrada por otra antes de guardar."""
    fila = CategoriaFactory()
    with connection.cursor() as cursor:  # la otra petición, en SQL: sin pasar por la red de seguridad del ORM
        cursor.execute(f"DELETE FROM {type(fila)._meta.db_table} WHERE id = %s", [fila.pk])
    fila.nombre = "Ocio"
    return fila


def test_una_fila_borrada_es_no_encontrado_sin_otra_consulta():
    fila = _borrada()
    with CaptureQueriesContext(connection) as consultas, pytest.raises(_NoEncontrada):
        guardar_fila(fila, ["nombre"], {}, no_encontrado=_NoEncontrada)
    # Model.NotUpdated (Django 6.0) ya dice que el UPDATE no tocó ninguna fila: no hace falta preguntar si existe
    assert [q["sql"] for q in consultas if q["sql"].startswith("SELECT")] == []


def test_sin_no_encontrado_sale_el_not_updated_de_django():
    fila = _borrada()
    with pytest.raises(type(fila).NotUpdated):
        guardar_fila(fila, ["nombre"], {})


def test_otro_error_de_la_base_de_datos_no_se_disfraza_de_no_encontrado(monkeypatch):
    fila = _borrada()  # la fila no está, pero el error es otro: es un 500, no un 404

    def save(*args, **kwargs):
        raise OperationalError("se ha caído la conexión")

    monkeypatch.setattr(fila, "save", save)
    with pytest.raises(OperationalError):
        guardar_fila(fila, ["nombre"], {}, no_encontrado=_NoEncontrada)
