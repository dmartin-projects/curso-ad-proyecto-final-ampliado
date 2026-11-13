"""Los ejercicios del 106: contar los tokens antes de enviar y Claude de principal con Groq de reserva a mitad de una
pregunta."""


import httpx2
import pytest
from django.core.cache import cache

from asistente.application.agent.agente import Agente
from asistente.domain.enums.motivo_parada import MotivoParada
from asistente.domain.vo.mensaje import Mensaje
from asistente.domain.vo.peticion_llm import PeticionLLM
from asistente.infrastructure.llm.llm_con_reserva import LLMConReserva
from asistente.tests.fakes.consultas_de_finanzas_fake import resumen
from asistente.tests.fakes.mundo import HOGAR, SEPTIEMBRE, Mundo, contexto
from asistente.tests.infrastructure.llm.test_openai_compatible_llm import Servidor, adapter, completion
from asistente.tests.llm_claude.respuestas import mensaje, tool_use
from asistente.tests.llm_claude.test_anthropic_llm import TOOL, Anthropic_
from core.infrastructure.cache.circuit_breaker import CircuitBreaker


def test_contar_los_tokens_sin_generar_nada():
    """Ejercicio 2: /v1/messages/count_tokens, con lo que se mandaría (sin max_tokens ni la caché)."""
    api = Anthropic_({"input_tokens": 2817})
    p = PeticionLLM(sistema="Eres el asistente.", mensajes=(Mensaje.usuario("¿Septiembre?"),), tools=(TOOL,))
    assert api.llm().contar_tokens(p) == 2817
    (enviado,) = api.peticiones
    assert set(enviado) == {"model", "system", "messages", "tools", "tool_choice"}
    assert "cache_control" not in enviado["system"][0]


@pytest.fixture
def circuitos():
    cache.clear()  # el estado de los circuit breakers vive en la caché


@pytest.mark.usefixtures("circuitos")
def test_claude_cae_a_mitad_y_groq_sigue_la_misma_pregunta():
    """Ejercicio 3: Claude pide una tool (con su razonamiento firmado) y en la vuelta siguiente devuelve 529. La reserva
    (Groq) recibe el historial con la tool call y su resultado, sin el razonamiento de Claude (no es suyo), y contesta."""
    mundo = Mundo()
    mundo.finanzas.resumenes[(HOGAR, SEPTIEMBRE)] = resumen(SEPTIEMBRE, gastos="776.59")
    firmado = {"type": "thinking", "thinking": "", "signature": "EqQBCgIYAhIM"}
    claude = Anthropic_(
        mensaje([firmado, tool_use("resumen_mes", {"mes": "2026-09"})], "tool_use"),
        httpx2.Response(529, json={"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}),
    )
    groq = Servidor(completion({"content": "En septiembre gastasteis 776,59 €."}))
    llm = LLMConReserva(
        [
            (claude.llm(), CircuitBreaker("llm:claude", umbral=3, enfriamiento=120)),
            (adapter(groq), CircuitBreaker("llm:groq", umbral=3, enfriamiento=120)),
        ]
    )

    r = Agente(llm=llm, tools=mundo.tools()).responder((Mensaje.usuario("¿Septiembre?"),), contexto())

    assert (r.motivo, r.texto) == (MotivoParada.FIN, "En septiembre gastasteis 776,59 €.")
    assert r.modelos == ("claude-haiku-5-5", "openai/gpt-oss-120b")
    usuario, asistente, herramienta = groq.peticiones[0]["messages"][1:]
    assert asistente["tool_calls"][0]["function"]["name"] == "resumen_mes"
    assert "signature" not in str(asistente)
    assert herramienta["role"] == "tool" and "776.59" in herramienta["content"]
