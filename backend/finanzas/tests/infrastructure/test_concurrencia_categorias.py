"""Módulo 87: la regla de los dos niveles se comprueba LEYENDO (el padre es raíz, la que se cuelga no tiene hijas). Dos
peticiones a la vez la cumplirían cada una con lo que leyó y dejarían tres niveles entre las dos: el repositorio bloquea
el árbol del hogar hasta el commit (bloquear_arbol). Con PostgreSQL de verdad y dos hilos, cada uno con su conexión."""

import threading
import time

import pytest
from django.db import connection

from conftest import CategoriaFactory, HogarFactory
from finanzas.application.modificar_categoria_use_case.dtos.modificar_categoria_input_dto import (
    ModificarCategoriaInputDTO,
)
from finanzas.domain.exceptions.demasiados_niveles_exception import DemasiadosNivelesException
from finanzas.infrastructure import container
from finanzas.infrastructure.database.models.categoria_model import Categoria as CategoriaModel
from finanzas.infrastructure.database.repositories.categoria_command_repository_orm import (
    CategoriaCommandRepositoryORM,
)
from finanzas.tests.fakes.mundo import actor


@pytest.mark.django_db(transaction=True)
def test_dos_cambios_de_padre_a_la_vez_no_dejan_tres_niveles(mocker):
    hogar = HogarFactory()
    x, y, z = (CategoriaFactory(hogar=hogar, nombre=n) for n in ("X", "Y", "Z"))  # las tres, raíces
    dentro, resultados = threading.Event(), {}
    guardar = CategoriaCommandRepositoryORM.guardar

    def guardar_y_esperar(self, categoria):
        guardar(self, categoria)
        if categoria.id == x.pk:  # A ya ha comprobado y guardado, pero aún no ha hecho commit
            dentro.set()
            time.sleep(0.5)  # el hueco en el que B, sin bloqueo, leería "Y no tiene hijas"

    mocker.patch.object(CategoriaCommandRepositoryORM, "guardar", guardar_y_esperar)

    def mover(nombre, categoria, padre):
        try:
            container.modificar_categoria().ejecutar(
                ModificarCategoriaInputDTO(hogar.pk, actor(), categoria.pk, {"padre_id": padre.pk})
            )
            resultados[nombre] = "ok"
        except DemasiadosNivelesException:
            resultados[nombre] = "tres niveles"
        finally:
            connection.close()

    a = threading.Thread(target=mover, args=("A", x, y))  # X bajo Y
    b = threading.Thread(target=mover, args=("B", y, z))  # Y bajo Z
    a.start()
    assert dentro.wait(5)
    b.start()
    a.join(10)
    b.join(10)

    assert resultados == {"A": "ok", "B": "tres niveles"}  # B esperó al commit de A, y ya vio a X debajo de Y
    padres = dict(CategoriaModel.objects.filter(hogar=hogar).values_list("nombre", "padre__nombre"))
    assert padres == {"X": "Y", "Y": None, "Z": None}
