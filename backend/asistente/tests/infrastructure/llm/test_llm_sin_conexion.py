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
