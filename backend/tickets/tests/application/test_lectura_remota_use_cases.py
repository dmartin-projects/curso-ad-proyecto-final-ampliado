"""Módulo 86b: el ticket lo lee una Lambda y lo escribe la app. Los tres use cases con fakes, y el recorrido entero
(la Lambda hablando con la app por una API en memoria)."""

from decimal import Decimal

import pytest

from tickets.application.entregar_lectura_use_case.dtos.entregar_lectura_input_dto import EntregarLecturaInputDTO
from tickets.application.leer_ticket_en_remoto_use_case.dtos.leer_ticket_en_remoto_input_dto import (
    LeerTicketEnRemotoInputDTO,
)
from tickets.application.reclamar_para_leer_use_case.dtos.reclamar_para_leer_input_dto import ReclamarParaLeerInputDTO
from tickets.domain.enums.estado_ticket import EstadoTicket
from tickets.domain.events.ticket_terminado_event import TicketTerminadoEvent
from tickets.domain.exceptions.datos_ilegibles_exception import DatosIlegiblesException
from tickets.infrastructure.ia.transitorio_ia_exception import TransitorioIAException
from tickets.tests.fakes.extractor_de_datos_fake import datos
from tickets.tests.fakes.lector_de_tickets_fake import TEXTO
from tickets.tests.fakes.mundo import HOGAR, Mundo

E = EstadoTicket


def test_reclamar_pasa_a_procesando_y_da_lo_justo_para_leer():
    mundo = Mundo()
    t = mundo.ticket()

    para_leer = mundo.reclamar_para_leer.ejecutar(ReclamarParaLeerInputDTO(t.id))

    assert (para_leer.ticket_id, para_leer.tipo_archivo, para_leer.texto) == (t.id, "image/jpeg", "")
    assert para_leer.url_archivo.startswith("https://") and para_leer.categorias == ("Supermercado", "Ocio")
    guardado = mundo.tickets.obtener(HOGAR, t.id)
    assert (guardado.estado, guardado.intentos) == (E.PROCESANDO, 1)


def test_reclamar_uno_terminado_no_hace_nada_y_uno_ya_leido_trae_su_texto():
    mundo = Mundo()
    assert mundo.reclamar_para_leer.ejecutar(ReclamarParaLeerInputDTO(mundo.ticket(E.PROCESADO).id)) is None
    leido = mundo.ticket(texto_ocr=TEXTO)  # un reprocesado: vuelve a pendiente con el texto de antes
    assert mundo.reclamar_para_leer.ejecutar(ReclamarParaLeerInputDTO(leido.id)).texto == TEXTO


def test_entregar_datos_apunta_el_gasto_y_repetir_la_entrega_no_crea_otro():
    mundo = Mundo()
    t = mundo.ticket()
    mundo.reclamar_para_leer.ejecutar(ReclamarParaLeerInputDTO(t.id))
    entrega = EntregarLecturaInputDTO(t.id, TEXTO, datos=datos())

    assert mundo.entregar.ejecutar(entrega) == E.PROCESADO
    assert mundo.entregar.ejecutar(entrega) == E.PROCESADO  # SQS: "al menos una vez"
    assert [g["total"] for g in mundo.gastos.gastos.values()] == [Decimal("4.85")]
    assert mundo.tickets.obtener(HOGAR, t.id).texto_ocr == TEXTO
    assert mundo.eventos.de_tipo(TicketTerminadoEvent) == [TicketTerminadoEvent(t.id)]


@pytest.mark.parametrize(("campo", "estado"), [("ilegible", E.REVISAR), ("fallo", E.ERROR)])
def test_entregar_sin_datos_lo_deja_para_la_persona_o_reprocesable(campo, estado):
    mundo = Mundo()
    t = mundo.ticket()
    mundo.reclamar_para_leer.ejecutar(ReclamarParaLeerInputDTO(t.id))
    assert mundo.entregar.ejecutar(EntregarLecturaInputDTO(t.id, "", **{campo: "motivo"})) == estado
    assert (mundo.tickets.obtener(HOGAR, t.id).error, mundo.gastos.gastos) == ("motivo", {})


@pytest.mark.parametrize("campos", [{}, {"ilegible": "x", "fallo": "y"}])
def test_una_entrega_lleva_exactamente_una_cosa(campos):
    with pytest.raises(ValueError):
        EntregarLecturaInputDTO(1, "", **campos)


def test_la_lambda_de_punta_a_punta():
    mundo = Mundo()
    t = mundo.ticket()

    assert mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(t.id)) == E.PROCESADO

    assert mundo.api.llamadas == ["reclamar", "descargar", "entregar"]
    assert mundo.extractor.llamadas == [(TEXTO, ["Supermercado", "Ocio"], None)]  # el OCR sirvió: sin imagen
    assert mundo.tickets.obtener(HOGAR, t.id).estado == E.PROCESADO and len(mundo.gastos.gastos) == 1


def test_la_lambda_sin_ocr_util_manda_la_imagen_y_con_texto_de_antes_no_repite_el_ocr():
    mundo = Mundo()
    mundo.lector.texto = "borroso"
    mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(mundo.ticket().id))
    assert mundo.extractor.llamadas[-1][2] == b"\x89PNG"

    mundo = Mundo()
    mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(mundo.ticket(texto_ocr=TEXTO).id))
    assert mundo.lector.lecturas == 0 and "descargar" not in mundo.api.llamadas


def test_la_lambda_con_un_ticket_ilegible_lo_deja_para_revisar():
    mundo = Mundo(respuesta=DatosIlegiblesException("no es un ticket"))
    t = mundo.ticket()
    assert mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(t.id)) == E.REVISAR


def test_la_lambda_con_un_ticket_ya_terminado_no_lo_toca():
    mundo = Mundo()
    assert mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(mundo.ticket(E.PROCESADO).id)) == "omitido"
    assert mundo.api.llamadas == ["reclamar"]


def test_un_error_pasajero_se_propaga_y_el_ticket_espera_al_siguiente_intento():
    """El handler marcará el mensaje como fallido: SQS lo vuelve a entregar y el segundo intento termina el ticket."""
    mundo = Mundo(respuesta=TransitorioIAException("429"))
    t = mundo.ticket()
    with pytest.raises(TransitorioIAException):
        mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(t.id))
    assert mundo.tickets.obtener(HOGAR, t.id).estado == E.PROCESANDO

    mundo.extractor.respuesta = datos()
    assert mundo.leer_en_remoto.ejecutar(LeerTicketEnRemotoInputDTO(t.id)) == E.PROCESADO
    assert mundo.tickets.obtener(HOGAR, t.id).intentos == 2
