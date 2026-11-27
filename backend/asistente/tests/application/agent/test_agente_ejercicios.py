"""Módulo 94, ejercicios 1 y 3: el presupuesto de tokens mira la vuelta que viene, y lo que no acaba bien avisa."""

import logging

from asistente.application.agent.limites import Limites
from asistente.domain.vo.mensaje import Mensaje
from asistente.tests.application.agent.test_agente import caro
from asistente.tests.fakes.llm_fake import LLMFake
from asistente.tests.fakes.mundo import contexto

PREGUNTA = (Mensaje.usuario("¿Cuánto gastamos?"),)


def test_con_margen_sigue_como_siempre(mundo):
    agente, llm = mundo.agente(
        [caro("resumen_mes"), LLMFake.responder("ok")], limites=Limites(max_tokens_por_pregunta=10000)
    )
    agente.responder(PREGUNTA, contexto())
    assert [p.usar_tools for p in llm.peticiones] == [True, True]


def test_una_pregunta_que_no_acaba_bien_se_registra_como_warning(mundo, caplog):
    agente, _ = mundo.agente(
        [LLMFake.llamar("resumen_mes", mes="2026-08"), LLMFake.llamar("resumen_mes", mes="2026-09")],
        limites=Limites(max_iteraciones=2),
    )

    with caplog.at_level(logging.INFO, logger="asistente.application.agent.agente"):
        agente.responder(PREGUNTA, contexto())

    (registro,) = [x for x in caplog.records if x.getMessage().startswith("Pregunta respondida")]
    assert (registro.levelname, registro.asistente["motivo"]) == ("WARNING", "limite_iteraciones")


def test_una_pregunta_que_acaba_bien_sigue_siendo_info(mundo, caplog):
    agente, _ = mundo.agente([LLMFake.responder("812 €")])

    with caplog.at_level(logging.INFO, logger="asistente.application.agent.agente"):
        agente.responder(PREGUNTA, contexto())

    assert [x.levelname for x in caplog.records] == ["INFO"]
