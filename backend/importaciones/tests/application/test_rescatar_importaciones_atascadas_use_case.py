"""RescatarImportacionesAtascadasUseCase con los fakes (módulos 75 y 88)."""

from datetime import date, timedelta
from decimal import Decimal

from importaciones.application.rescatar_importaciones_atascadas_use_case.dtos.rescatar_importaciones_atascadas_input_dto import (  # noqa: E501
    RescatarImportacionesAtascadasInputDTO,
)
from importaciones.domain.bo.fila import Fila
from importaciones.domain.enums.accion import Accion
from importaciones.domain.enums.estado_importacion import EstadoImportacion
from importaciones.domain.events.extracto_subido_event import ExtractoSubidoEvent
from importaciones.domain.events.importacion_confirmada_event import ImportacionConfirmadaEvent
from importaciones.domain.events.importacion_terminada_event import ImportacionTerminadaEvent
from importaciones.tests.fakes.mundo import AHORA, Mundo

E = EstadoImportacion
RESCATAR = RescatarImportacionesAtascadasInputDTO()


def fila(n, accion, movimiento_id=None):
    return Fila(n, date(2026, 10, n), f"F{n}", Decimal("-1"), f"h{n}", accion, movimiento_id=movimiento_id)


def atascada(mundo, estado, *, minutos, subida_hace_horas=1):
    imp = mundo.importacion(estado)
    mundo.importaciones.actualizado[imp.id] = AHORA - timedelta(minutes=minutos)
    mundo.importaciones.creado[imp.id] = AHORA - timedelta(hours=subida_hace_horas)
    return imp


def test_cada_una_se_relanza_desde_donde_se_quedo():
    mundo = Mundo()
    olvidada = atascada(mundo, E.PENDIENTE, minutos=90)  # el broker no respondió al subirla
    a_medias = atascada(mundo, E.ANALIZANDO, minutos=90)  # el worker murió analizando
    importando = atascada(mundo, E.IMPORTANDO, minutos=90)  # se perdió el cierre del chord
    mundo.importaciones.crear_filas(
        importando.id, [fila(1, Accion.CREAR, 99), fila(2, Accion.CREAR), fila(3, Accion.DUPLICADA)]
    )
    viva = atascada(mundo, E.IMPORTANDO, minutos=5)

    assert mundo.rescatar.ejecutar(RESCATAR) == 3
    pendiente = [f.id for f in mundo.importaciones.filas.values() if f.numero == 2]
    assert mundo.eventos.publicados == [
        ExtractoSubidoEvent(olvidada.id),
        ExtractoSubidoEvent(a_medias.id),
        ImportacionConfirmadaEvent(importando.id, tuple(pendiente)),  # solo la que falta, sin la duplicada
    ]
    assert mundo.importaciones.por_id(a_medias.id).estado == E.PENDIENTE  # para que analizar la pueda reclamar
    assert mundo.importaciones.por_id(viva.id).estado == E.IMPORTANDO
    assert mundo.rescatar.ejecutar(RESCATAR) == 0


def test_pasadas_unas_horas_va_a_error():
    mundo = Mundo()
    vieja = atascada(mundo, E.ANALIZANDO, minutos=90, subida_hace_horas=7)

    mundo.rescatar.ejecutar(RESCATAR)

    assert mundo.importaciones.por_id(vieja.id).estado == E.ERROR
    assert mundo.eventos.publicados == [ImportacionTerminadaEvent(vieja.id, "csv", completada=False)]
