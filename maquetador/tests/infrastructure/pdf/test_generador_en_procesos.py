"""El generador en un pool de procesos "spawn" (módulo 118): el mismo PDF, maquetado en otro intérprete."""

import os

import pytest

from maquetador.domain.enums.idioma import Idioma
from maquetador.infrastructure.pdf.generador_en_procesos import GeneradorEnProcesos
from tests.fakes.datos import datos_de_octubre
from tests.infrastructure.conftest import texto_pdf


@pytest.fixture
def en_procesos():
    g = GeneradorEnProcesos(procesos=2)
    yield g
    g.cerrar()


def test_maqueta_en_otro_proceso(en_procesos, generado):
    en_procesos.calentar()
    assert {en_procesos.pool.submit(os.getpid).result() for _ in range(4)} - {os.getpid()}  # en otro proceso

    texto = texto_pdf(en_procesos.pdf(datos_de_octubre(), Idioma.ES, generado))

    assert "Casa · Octubre 2026" in texto and "Generado el 1 de noviembre de 2026 a las 07:00." in texto


def test_los_procesos_no_son_un_fork_del_servidor(en_procesos):
    assert en_procesos.pool._mp_context.get_start_method() == "spawn"
