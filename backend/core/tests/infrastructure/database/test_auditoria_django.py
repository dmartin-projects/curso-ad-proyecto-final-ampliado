"""AuditoriaDjango (módulo 87): qué queda en la auditoría de un BO."""

import pytest

from core.domain.enums.accion import Accion
from core.infrastructure.database.auditoria_django import AuditoriaDjango
from core.models import RegistroAuditoria
from finanzas.domain.bo.categoria import Categoria

pytestmark = pytest.mark.django_db


def test_al_borrar_queda_la_foto_de_lo_que_habia():
    categoria = Categoria(hogar_id=1, nombre="Ocio", color="#ff9800", icono="cine", orden=3, id=7)
    AuditoriaDjango().registrar(Accion.BORRAR, categoria, usuario_id=None)

    registro = RegistroAuditoria.objects.get()
    assert registro.representacion == "Ocio"
    # {campo: [antes, después]}, como al modificar: después no hay nada
    assert registro.cambios == {
        "nombre": ["Ocio", None],
        "padre": ["None", None],
        "color": ["#ff9800", None],
        "icono": ["cine", None],
        "orden": ["3", None],
        "es_ingreso": ["False", None],
    }


def test_al_modificar_solo_lo_que_cambia():
    antes = Categoria(hogar_id=1, nombre="Ocio", id=7)
    despues = Categoria(hogar_id=1, nombre="Ocio y cine", id=7)
    AuditoriaDjango().registrar(Accion.MODIFICAR, despues, usuario_id=None, antes=antes)
    assert RegistroAuditoria.objects.get().cambios == {"nombre": ["Ocio", "Ocio y cine"]}
