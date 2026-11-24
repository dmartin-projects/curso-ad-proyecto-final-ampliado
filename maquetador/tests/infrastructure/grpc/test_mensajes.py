"""Del mensaje de Protobuf al modelo del servicio (módulo 118)."""

import pytest

from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException
from maquetador.infrastructure.grpc.generado.gastos.maquetador.v1 import maquetador_pb2 as pb
from maquetador.infrastructure.grpc.mensajes import a_entrada
from tests.fakes.datos import datos_de_octubre
from tests.infrastructure.grpc.peticion import peticion


def test_ida_y_vuelta():
    datos = datos_de_octubre()
    entrada = a_entrada(peticion(datos, "en"))
    assert entrada.datos == datos and entrada.idioma == "en"


def test_sin_variacion_ni_categoria_son_none_no_cero_ni_vacio():
    """`variacion` es un mensaje (tiene presencia) y `categoria`, optional: «no viene» no es 0 ni ""."""
    p = peticion(datos_de_octubre())
    p.datos.resumen.ClearField("variacion")
    entrada = a_entrada(p)
    assert entrada.datos.resumen.variacion is None
    assert entrada.datos.movimientos[1].categoria is None and entrada.datos.movimientos[0].categoria == "Comida"


@pytest.mark.parametrize("valor", ["", "1,5", "abc", "NaN", "Infinity"])
def test_un_decimal_que_no_es_un_numero(valor):
    p = peticion(datos_de_octubre())
    p.datos.resumen.gastos.valor = valor
    with pytest.raises(DatosInvalidosException, match="no es un decimal"):
        a_entrada(p)


def test_una_peticion_vacia_no_es_un_informe():
    with pytest.raises(DatosInvalidosException, match="no es una fecha"):
        a_entrada(pb.MaquetarInformeRequest())
