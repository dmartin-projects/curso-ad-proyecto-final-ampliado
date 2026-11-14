"""Módulo 97: mientras habla el modelo, la conexión a la base de datos no se queda ocupada."""

import pytest
from django.db import connection, transaction

from asistente.domain.vo.mensaje import Mensaje
from asistente.domain.vo.peticion_llm import PeticionLLM
from asistente.infrastructure.llm.llm_sin_conexion import LLMSinConexion

PETICION = PeticionLLM(sistema="", mensajes=(Mensaje.usuario("hola"),))


def consultar() -> int:
    with connection.cursor() as c:
        c.execute("SELECT 1")
        return c.fetchone()[0]


class Espia:
    """Un modelo que apunta si, al llamarlo, la conexión seguía abierta."""

    modelo = "espia"

    def __init__(self):
        self.abierta = []

    def generar(self, peticion):
        self.abierta.append(connection.connection is not None)
        return "respuesta"

    def generar_en_streaming(self, peticion, al_texto):
        return self.generar(peticion)


@pytest.mark.django_db(transaction=True)  # sin la transacción de cada test: como en una petición de verdad
def test_suelta_la_conexion_antes_de_llamar_y_la_siguiente_consulta_abre_otra():
    consultar()
    assert connection.connection is not None
    espia = Espia()
    llm = LLMSinConexion(espia)

    assert llm.generar(PETICION) == "respuesta"
    assert llm.generar_en_streaming(PETICION, print) == "respuesta"
    assert espia.abierta == [False, False]
    assert consultar() == 1  # Django vuelve a conectar sola


@pytest.mark.django_db(transaction=True)
def test_dentro_de_una_transaccion_no_la_cierra():
    espia = Espia()
    with transaction.atomic():
        consultar()
        LLMSinConexion(espia).generar(PETICION)
        assert consultar() == 1  # la transacción sigue viva
    assert espia.abierta == [True]


def test_contar_tokens_por_defecto_estima_y_los_decorators_lo_pasan_al_de_dentro(settings):
    """Módulo 106, ejercicio 2: el port tiene contar_tokens (por defecto, la estimación del 96, sin red); los
    decorators lo pasan al de dentro, y el adapter de Anthropic lo sobrescribe con count_tokens."""
    from asistente.infrastructure import container
    from asistente.infrastructure.llm.llm_con_reserva import LLMConReserva
    from asistente.infrastructure.telemetria.llm_medido import LLMMedido
    from asistente.tests.fakes.llm_fake import LLMFake
    from core.infrastructure.cache.circuit_breaker import CircuitBreaker

    class Contador(LLMFake):  # como AnthropicLLM: su proveedor los cuenta
        def contar_tokens(self, peticion):
            return 1234

    medido = LLMMedido(Contador([]), proveedor="anthropic", base_url="https://x", precio=lambda m: None)
    cadena = LLMSinConexion(LLMConReserva([(medido, CircuitBreaker("llm:contador"))]))
    assert cadena.contar_tokens(PETICION) == 1234  # los tres decorators lo pasan
    assert LLMFake([]).contar_tokens(PETICION) > 0
    settings.GROQ_API_KEY = "clave"
    cadena = container.llm()  # LLMSinConexion(LLMConReserva([(LLMMedido(OpenAICompatibleLLM), …), …]))
    assert cadena.contar_tokens(PETICION) == LLMFake([]).contar_tokens(PETICION)  # Groq: la estimación
