"""Módulo 103: valorar una respuesta (idempotente, solo las propias), quitarla, y la cola de revisión."""

from datetime import UTC, datetime, timedelta

import pytest

from asistente.application.informe_de_valoraciones_use_case.dtos.informe_de_valoraciones_input_dto import (
    InformeDeValoracionesInputDTO,
)
from asistente.application.informe_de_valoraciones_use_case.informe_de_valoraciones_use_case import (
    InformeDeValoracionesUseCase,
)
from asistente.application.quitar_valoracion_use_case.dtos.quitar_valoracion_input_dto import QuitarValoracionInputDTO
from asistente.application.quitar_valoracion_use_case.quitar_valoracion_use_case import QuitarValoracionUseCase
from asistente.application.revisar_valoracion_use_case.dtos.revisar_valoracion_input_dto import (
    RevisarValoracionInputDTO,
)
from asistente.application.revisar_valoracion_use_case.revisar_valoracion_use_case import RevisarValoracionUseCase
from asistente.application.valorar_respuesta_use_case.dtos.valorar_respuesta_input_dto import ValorarRespuestaInputDTO
from asistente.application.valorar_respuesta_use_case.valorar_respuesta_use_case import ValorarRespuestaUseCase
from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from asistente.domain.exceptions.respuesta_no_encontrada_exception import RespuestaNoEncontradaException
from asistente.domain.read_models.respuesta_valorable import RespuestaValorable
from asistente.tests.fakes.mundo import ANA, HOGAR, reloj
from asistente.tests.fakes.valoracion_repositorio_fake import ValoracionRepositorioFake
from core.domain.enums.rol import Rol
from core.domain.vo.actor import Actor
from core.tests.fakes.unidad_de_trabajo_fake import UnidadDeTrabajoFake

CONVERSACION, RESPUESTA = 12, 40
AHORA = datetime(2026, 10, 29, 10, 0, tzinfo=UTC)
LECTORA = Actor(ANA, Rol.LECTOR)


@pytest.fixture
def repo():
    r = ValoracionRepositorioFake()
    r.respuestas[(ANA, HOGAR, CONVERSACION, RESPUESTA)] = RespuestaValorable(RESPUESTA, "96.2")
    return r


def valorar(repo, valor, comentario="", mensaje=RESPUESTA, actor=LECTORA):
    caso = ValorarRespuestaUseCase(valoraciones=repo, consultas=repo, reloj=reloj(AHORA), uow=UnidadDeTrabajoFake(repo))
    return caso.ejecutar(ValorarRespuestaInputDTO(HOGAR, actor, CONVERSACION, mensaje, valor, comentario))


def test_valorar_dos_veces_cambia_la_misma_un_lector_tambien_puede(repo):
    valorar(repo, ValorDeValoracion.MAL, "No es esa cifra")
    salida = valorar(repo, ValorDeValoracion.BIEN)
    (v,) = repo.todos()
    assert (salida.valor, salida.comentario) == ("bien", "")
    assert (v.valor, v.prompt, v.creada) == (ValorDeValoracion.BIEN, "96.2", AHORA)  # la versión de LA RESPUESTA


def test_lo_que_no_es_una_respuesta_suya_no_existe(repo):
    with pytest.raises(RespuestaNoEncontradaException):
        valorar(repo, ValorDeValoracion.MAL, mensaje=RESPUESTA + 1)  # una pregunta, una de otra persona…
    with pytest.raises(RespuestaNoEncontradaException):
        valorar(repo, ValorDeValoracion.MAL, actor=Actor(ANA + 1, Rol.ADMIN))  # ni siendo admin del hogar
    assert repo.todos() == []


def test_quitarla_es_idempotente(repo):
    quitar = QuitarValoracionUseCase(valoraciones=repo, consultas=repo, uow=UnidadDeTrabajoFake(repo))
    valorar(repo, ValorDeValoracion.MAL)
    entrada = QuitarValoracionInputDTO(HOGAR, LECTORA, CONVERSACION, RESPUESTA)
    quitar.ejecutar(entrada)
    quitar.ejecutar(entrada)  # otra vez: nada que quitar, y no es un error
    assert repo.todos() == []


def test_la_cola_solo_tiene_los_mal_sin_revisar(repo):
    valorar(repo, ValorDeValoracion.MAL, "Se inventa agosto")
    repo.respuestas[(ANA, HOGAR, CONVERSACION, RESPUESTA + 2)] = RespuestaValorable(RESPUESTA + 2, "96.2")
    valorar(repo, ValorDeValoracion.BIEN, mensaje=RESPUESTA + 2)
    informe = InformeDeValoracionesUseCase(consultas=repo, reloj=reloj(AHORA + timedelta(days=1)))
    salida = informe.ejecutar(InformeDeValoracionesInputDTO())
    assert [(v.prompt, v.bien, v.mal) for v in salida.por_version] == [("96.2", 1, 1)]
    (pendiente,) = salida.pendientes
    assert pendiente.comentario == "Se inventa agosto"

    RevisarValoracionUseCase(valoraciones=repo, uow=UnidadDeTrabajoFake(repo)).ejecutar(
        RevisarValoracionInputDTO(pendiente.id, EstadoDeValoracion.CASO)
    )
    assert informe.ejecutar(InformeDeValoracionesInputDTO()).pendientes == ()
    fuera = InformeDeValoracionesUseCase(consultas=repo, reloj=reloj(AHORA + timedelta(days=8)))
    assert fuera.ejecutar(InformeDeValoracionesInputDTO(dias=7)).por_version == ()  # de hace más de una semana
