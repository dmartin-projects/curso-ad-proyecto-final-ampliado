"""Módulo 72: la migración 0002 da a un hogar que ya existía las categorías de uno nuevo, en dos INSERT."""

import importlib

import pytest
from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from conftest import HogarFactory
from finanzas.application.crear_categorias_por_defecto_use_case.dtos.crear_categorias_por_defecto_input_dto import (
    CrearCategoriasPorDefectoInputDTO,
)
from finanzas.infrastructure import container
from finanzas.infrastructure.database.models.categoria_model import Categoria as CategoriaModel

pytestmark = pytest.mark.django_db
migracion = importlib.import_module("finanzas.migrations.0002_categorias_hogares_existentes")


def _categorias(hogar_id):
    filas = CategoriaModel.objects.filter(hogar_id=hogar_id).values_list(
        "padre__nombre", "nombre", "color", "icono", "orden", "es_ingreso"
    )
    return sorted(filas, key=lambda f: (f[0] or "", f[1]))


def _inserts(consultas):
    return [q["sql"][:6] for q in consultas if q["sql"].startswith("INSERT")]


def test_un_hogar_anterior_a_la_migracion_queda_como_uno_nuevo_y_los_dos_en_dos_insert():
    viejo = HogarFactory()  # sin el use case: sin categorías, como un hogar de antes de la migración
    with CaptureQueriesContext(connection) as consultas:
        migracion.crear(apps, None)  # con los modelos de hoy: tienen los campos que usa la migración
    assert _inserts(consultas) == ["INSERT", "INSERT"]

    nuevo = HogarFactory()
    with CaptureQueriesContext(connection) as consultas:
        container.crear_categorias_por_defecto().ejecutar(CrearCategoriasPorDefectoInputDTO(nuevo.pk))
    assert _inserts(consultas) == ["INSERT", "INSERT"]

    assert _categorias(viejo.pk) == _categorias(nuevo.pk)
    assert len(_categorias(nuevo.pk)) == 22
