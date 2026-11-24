"""Quién hace el PDF (módulo 118): INFORMES_MAQUETADOR elige el adapter; el use case es el mismo."""

import pytest

from informes.domain.exceptions.maquetador_no_disponible_exception import MaquetadorNoDisponibleException
from informes.infrastructure import container
from informes.infrastructure.grpc.maquetador_grpc import MaquetadorGrpc
from informes.infrastructure.pdf.maquetador_weasyprint import MaquetadorWeasyPrint
from informes.infrastructure.tasks.generar_informe_task import generar_informe


def test_local_por_defecto():
    assert isinstance(container.maquetador(), MaquetadorWeasyPrint)


def test_grpc_con_su_destino_su_deadline_y_su_circuito(settings):
    settings.INFORMES_MAQUETADOR, settings.MAQUETADOR_GRPC_DESTINO = "grpc", "maquetador:50051"

    del_worker, de_la_vista_previa = container.maquetador(), container.ver_vista_previa().maquetador

    assert isinstance(del_worker, MaquetadorGrpc) and del_worker.destino == "maquetador:50051"
    assert (del_worker.timeout, de_la_vista_previa.timeout) == (60.0, 6.0)
    assert del_worker.circuito.clave_abierto == "cb:maquetador:maquetador:50051:abierto"  # uno por destino


def test_otro_valor_no_arranca(settings):
    settings.INFORMES_MAQUETADOR = "rest"
    with pytest.raises(ValueError, match="local, grpc o sombra"):
        container.maquetador()


def test_la_tarea_reintenta_un_maquetador_que_ahora_no_puede():
    assert MaquetadorNoDisponibleException in generar_informe.autoretry_for


def test_grpc_sin_secreto_no_se_monta(settings):
    from django.core.exceptions import ImproperlyConfigured

    settings.INFORMES_MAQUETADOR, settings.MAQUETADOR_SECRETO = "grpc", ""
    with pytest.raises(ImproperlyConfigured, match="MAQUETADOR_SECRETO"):
        container.maquetador()


def test_ejercicio_2_el_maquetador_recibe_la_zona_horaria_del_proyecto(settings):
    settings.INFORMES_MAQUETADOR = "grpc"
    assert container.maquetador().zona_horaria == "Europe/Madrid"  # TIME_ZONE: la del «Generado el …» local
