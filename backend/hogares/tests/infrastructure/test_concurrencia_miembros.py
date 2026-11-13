"""Módulos 71 y 88: dos administradores, y cada uno echa al otro a la vez. La regla (el último no se va) se cumple con
las filas bloqueadas; y el orden de los bloqueos (primero todos los administradores, en orden de pk) hace que la
segunda petición ESPERE a la primera en vez de quedarse en un deadlock, que PostgreSQL resuelve abortando una: un 500
en vez del 409 ultimo_administrador. Con PostgreSQL de verdad y dos hilos, cada uno con su conexión."""

import threading
import time

import pytest
from django.db import connection

from conftest import HogarFactory, MembresiaFactory
from core.domain.enums.rol import Rol
from core.domain.vo.actor import Actor
from hogares.application.expulsar_miembro_use_case.dtos.expulsar_miembro_input_dto import ExpulsarMiembroInputDTO
from hogares.domain.exceptions.ultimo_administrador_exception import UltimoAdministradorException
from hogares.infrastructure import container
from hogares.infrastructure.database.models.membresia_model import Membresia as MembresiaModel
from hogares.infrastructure.database.repositories.membresia_command_repository_orm import (
    MembresiaCommandRepositoryORM,
)


@pytest.mark.django_db(transaction=True)
def test_dos_administradores_que_se_echan_a_la_vez_uno_recibe_ultimo_administrador(mocker):
    hogar = HogarFactory()
    x, y = (MembresiaFactory(hogar=hogar, rol="admin") for _ in range(2))
    dentro, resultados = threading.Event(), {}
    obtener = MembresiaCommandRepositoryORM.obtener

    def obtener_y_esperar(self, *args, **kwargs):
        membresia = obtener(self, *args, **kwargs)
        if threading.current_thread().name == "A":  # A ya tiene sus bloqueos: que B llegue mientras tanto
            dentro.set()
            time.sleep(0.5)
        return membresia

    mocker.patch.object(MembresiaCommandRepositoryORM, "obtener", obtener_y_esperar)

    def echar(quien, a_quien):
        try:
            container.expulsar_miembro().ejecutar(
                ExpulsarMiembroInputDTO(hogar.pk, Actor(usuario_id=quien.usuario_id, rol=Rol.ADMIN), a_quien.pk)
            )
            resultados[threading.current_thread().name] = "fuera"
        except UltimoAdministradorException:
            resultados[threading.current_thread().name] = "ultimo_administrador"
        except Exception as e:  # noqa: BLE001  (un deadlock: lo que no debe pasar)
            resultados[threading.current_thread().name] = type(e).__name__
        finally:
            connection.close()

    a = threading.Thread(target=echar, args=(y, x), name="A")  # Y echa a X
    b = threading.Thread(target=echar, args=(x, y), name="B")  # X echa a Y
    a.start()
    assert dentro.wait(5)
    b.start()
    a.join(10)
    b.join(10)

    assert resultados == {"A": "fuera", "B": "ultimo_administrador"}
    assert list(MembresiaModel.objects.filter(hogar=hogar).values_list("pk", flat=True)) == [y.pk]
