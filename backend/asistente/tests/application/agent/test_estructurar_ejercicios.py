"""Módulo 96, ejercicio 3: las preguntas de seguimiento, sin repetidas ni las que el usuario ya ha hecho."""

import json

from asistente.application.agent.estructurar import estructurar
from asistente.domain.vo.mensaje import Mensaje
from asistente.tests.fakes.llm_fake import LLMFake

CONVERSACION = (Mensaje.usuario("¿Cuánto gastamos en septiembre?"), Mensaje.modelo(texto="Gastasteis 812,40 €."))


def test_sin_repetidas_ni_la_pregunta_ya_hecha_y_sin_perder_sitio():
    seguimiento = [
        "¿Y en agosto?",
        "¿cuánto gastamos en septiembre",  # la del usuario, con otras mayúsculas y sin el cierre
        "¿Y en agosto?",  # repetida
        "¿En qué categoría?",
        "¿Y el año pasado?",
    ]
    respuesta = json.dumps({"texto": "Gastasteis 812,40 €.", "cifras": [], "seguimiento": seguimiento})
    forma, _ = estructurar(LLMFake([LLMFake.responder(respuesta)]), CONVERSACION)
    assert forma.seguimiento == ("¿Y en agosto?", "¿En qué categoría?", "¿Y el año pasado?")
