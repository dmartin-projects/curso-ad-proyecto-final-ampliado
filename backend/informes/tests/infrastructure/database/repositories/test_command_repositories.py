"""Contract test del repositorio de informes (módulo 88): el del ORM y el de memoria."""

import pytest

from conftest import HogarFactory
from core.domain.vo.mes import Mes
from informes.domain.bo.informe import Informe
from informes.infrastructure.database.repositories.informe_command_repository_orm import InformeCommandRepositoryORM
from informes.tests.fakes.informe_command_repository_fake import InformeCommandRepositoryFake


@pytest.fixture(params=["memoria", "orm"])
def entorno(request):
    if request.param == "memoria":
        return InformeCommandRepositoryFake(), 1
    request.getfixturevalue("db")
    return InformeCommandRepositoryORM(), HogarFactory().pk


def test_uno_por_hogar_y_mes(entorno):
    repo, hogar = entorno
    assert repo.del_mes(hogar, Mes(2026, 10)) is None
    nuevo = Informe(hogar, Mes(2026, 10), tamano=3)
    assert repo.guardar(nuevo, repo.subir(hogar, Mes(2026, 10), b"pdf")) is None and nuevo.id and nuevo.archivo
    leido = repo.del_mes(hogar, Mes(2026, 10))
    assert (leido.id, leido.tamano, leido.archivo) == (nuevo.id, 3, nuevo.archivo)
    otro = repo.subir(hogar, Mes(2026, 10), b"otro")
    assert otro != nuevo.archivo  # un nombre nuevo cada vez
    assert repo.guardar(leido, otro) == nuevo.archivo  # el viejo, para borrarlo al confirmar
    assert repo.del_mes(hogar, Mes(2026, 9)) is None


def test_descartar_solo_borra_lo_que_no_usa_ningun_informe(entorno):
    repo, hogar = entorno
    usado, suelto = repo.subir(hogar, Mes(2026, 10), b"pdf"), repo.subir(hogar, Mes(2026, 10), b"pdf")
    repo.guardar(Informe(hogar, Mes(2026, 10), tamano=3), usado)
    repo.descartar(usado)  # un on_commit que falló con el informe ya guardado: se queda
    repo.descartar(suelto)  # la transacción no se confirmó: fuera
    assert existe(repo, usado) and not existe(repo, suelto)


def existe(repo, archivo) -> bool:
    if isinstance(repo, InformeCommandRepositoryFake):
        return archivo in repo.archivos
    from django.core.files.storage import default_storage

    return default_storage.exists(archivo)
