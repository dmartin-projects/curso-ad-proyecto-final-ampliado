"""Módulo 103: una valoración se cambia (una por persona y respuesta) y un 👎 se revisa una vez."""

from datetime import UTC, datetime

import pytest

from asistente.domain.bo.valoracion import Valoracion
from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from core.domain.exceptions.validacion_exception import ValidacionException

CREADA = datetime(2026, 10, 29, 10, 0, tzinfo=UTC)


def mal(comentario="  la cifra \n no cuadra ") -> Valoracion:
    return Valoracion(7, 3, 40, ValorDeValoracion.MAL, "96.2", CREADA, comentario)


def test_el_comentario_sin_espacios_de_mas_y_con_limite():
    assert mal().comentario == "la cifra no cuadra"
    with pytest.raises(ValidacionException, match="500"):
        mal("x" * 501)


def test_un_mal_revisado_vuelve_a_la_cola_si_cambia_lo_que_dice():
    v = mal()
    v.revisar(EstadoDeValoracion.DESCARTADA)
    v.cambiar(ValorDeValoracion.MAL, "la cifra   no cuadra")  # lo mismo: sigue revisada
    assert v.estado == EstadoDeValoracion.DESCARTADA
    v.cambiar(ValorDeValoracion.MAL, "y además se inventa agosto")  # otra cosa: hay que mirarla otra vez
    assert v.estado == EstadoDeValoracion.PENDIENTE


def test_solo_se_revisan_los_mal_y_una_revision_decide():
    with pytest.raises(ValidacionException, match="caso o la descarta"):
        mal().revisar(EstadoDeValoracion.PENDIENTE)
    bien = mal()
    bien.cambiar(ValorDeValoracion.BIEN, "")
    with pytest.raises(ValidacionException, match="marcadas como mal"):
        bien.revisar(EstadoDeValoracion.CASO)
