"""Quién hace el PDF (módulo 118): INFORMES_MAQUETADOR elige el adapter; el use case es el mismo."""

import pytest

from core.domain.enums.tipo_de_token import TipoDeToken
from core.domain.vo.credencial_de_persona import CredencialDePersona
from core.infrastructure.identidad.auth_de_servicio import AuthDeServicio
from core.infrastructure.identidad.auth_delegada import AuthDelegada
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
    with pytest.raises(ValueError, match="local, grpc, sombra o cola"):
        container.maquetador()


def test_la_tarea_reintenta_un_maquetador_que_ahora_no_puede():
    assert MaquetadorNoDisponibleException in generar_informe.autoretry_for


def test_grpc_sin_la_clave_de_gastos_backend_no_se_monta(settings):
    """Módulo 119: sin identidad no hay llamada (y no hay un «sin autenticación» al que caer)."""
    from django.core.exceptions import ImproperlyConfigured

    settings.INFORMES_MAQUETADOR = "grpc"
    settings.CLIENTE_DE_SERVICIO = settings.CLIENTE_DE_SERVICIO | {"clave": ""}
    with pytest.raises(ImproperlyConfigured, match="GASTOS_BACKEND_CLAVE_OAUTH"):
        container.maquetador()


def test_grpc_pide_el_token_para_la_audiencia_del_maquetador(settings):
    settings.INFORMES_MAQUETADOR = "grpc"
    assert container.maquetador().audiencia == "https://maquetador.gastos.internal"


def test_ejercicio_2_el_maquetador_recibe_la_zona_horaria_del_proyecto(settings):
    settings.INFORMES_MAQUETADOR = "grpc"
    assert container.maquetador().zona_horaria == "Europe/Madrid"  # TIME_ZONE: la del «Generado el …» local


def test_sin_url_de_estadisticas_el_informe_no_las_pide(settings):
    settings.INFORMES_ESTADISTICAS_URL = ""
    assert container.generar_informe().estadisticas is None


def test_con_url_las_pide_por_http_con_su_audiencia_su_timeout_y_su_circuito(settings):
    from informes.infrastructure.estadisticas.estadisticas_por_http import EstadisticasPorHttp

    settings.INFORMES_ESTADISTICAS_URL = "http://estadisticas-api:8000"
    e = container.generar_informe().estadisticas
    assert isinstance(e, EstadisticasPorHttp) and e.timeout == 2.0
    assert e.auth.audiencia == "https://estadisticas.gastos.internal"
    assert e.circuito.clave_abierto == "cb:estadisticas:http://estadisticas-api:8000:abierto"
    assert isinstance(e.auth, AuthDeServicio)  # el día 1: en su propio nombre
    # Módulo 123: la vista previa, solo en nombre de una persona (con su token); sin él, sin la sección
    assert container.ver_vista_previa().estadisticas is None
    delegada = container.ver_vista_previa(CredencialDePersona("eyJ…", TipoDeToken.JWT)).estadisticas
    assert isinstance(delegada.auth, AuthDelegada) and delegada.auth.scopes == {"gastos:leer"}
    assert delegada.auth.audiencia == "https://estadisticas.gastos.internal"
    assert delegada.circuito.clave_abierto == e.circuito.clave_abierto  # el mismo destino, el mismo circuito
