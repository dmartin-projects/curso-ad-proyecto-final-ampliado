"""GenerarInformeUseCase con fakes (módulos 88 y 119)."""

from datetime import date

import pytest

from core.domain.vo.mes import Mes
from informes.application.generar_informe_use_case.dtos.generar_informe_input_dto import GenerarInformeInputDTO
from informes.domain.events.informe_generado_event import InformeGeneradoEvent
from informes.tests.fakes.estadisticas_fake import EstadisticasFake, estadisticas_de_octubre

OCT = Mes(2026, 10)


def test_regenerar_reutiliza_el_informe_y_devuelve_el_archivo_viejo(mundo):
    _, generar, informes, eventos = mundo
    primero = generar.ejecutar(GenerarInformeInputDTO(1, OCT, enviar=False))
    segundo = generar.ejecutar(GenerarInformeInputDTO(1, OCT, usuario_id=7))
    assert segundo.id == primero.id and segundo.archivo != primero.archivo and segundo.tamano > 0
    assert not segundo.automatico and len(informes.todos()) == 1
    assert eventos.publicados == [
        InformeGeneradoEvent(primero.id, False, None),
        InformeGeneradoEvent(primero.id, True, primero.archivo),
    ]


def test_el_informe_automatico_se_manda_una_vez(mundo):
    _, generar, _, eventos = mundo
    primero = generar.ejecutar(GenerarInformeInputDTO(1, OCT))  # Beat
    generar.ejecutar(GenerarInformeInputDTO(1, OCT))  # Beat, otra vez (relanzada o reentregada)
    assert [e.enviar for e in eventos.publicados if isinstance(e, InformeGeneradoEvent)] == [True, False]
    assert primero.id is not None


def test_si_la_transaccion_falla_el_pdf_ya_subido_se_descarta(mundo, monkeypatch):
    """El PDF se sube antes de la transacción (con S3 es red); si esta no se confirma, no queda huérfano."""
    _, generar, informes, _ = mundo
    primero = generar.ejecutar(GenerarInformeInputDTO(1, OCT, enviar=False))

    def se_cae(*args):
        raise RuntimeError("la base de datos se cae")

    monkeypatch.setattr(informes, "guardar", se_cae)
    with pytest.raises(RuntimeError):
        generar.ejecutar(GenerarInformeInputDTO(1, OCT, usuario_id=7))
    assert informes.archivos == {primero.archivo}  # el nuevo, fuera; el que usa el informe, intacto


def test_el_pdf_se_maqueta_con_los_datos_que_da_el_query_port(mundo):
    """El maquetador no lee nada: recibe del use case los datos que este pide a IDatosDelInforme."""
    _, generar, _, _ = mundo
    informe = generar.ejecutar(GenerarInformeInputDTO(3, OCT, enviar=False))
    (datos,) = generar.maquetador.maquetados
    assert datos.hogar == "Hogar 3" and datos.resumen.mes == date(2026, 10, 1)
    assert informe.tamano == len(b"%PDF-1.7 Hogar 3 2026-10")


# ── Módulo 119: la sección de estadísticas (otro servicio) y su degradación ──
def con_estadisticas(mundo, estadisticas):
    _, generar, _, _ = mundo
    generar.estadisticas = estadisticas
    return generar


def test_el_informe_lleva_las_estadisticas_del_mes(mundo):
    estadisticas = EstadisticasFake()
    generar = con_estadisticas(mundo, estadisticas)
    generar.ejecutar(GenerarInformeInputDTO(3, OCT, enviar=False))
    (datos,) = generar.maquetador.maquetados
    assert estadisticas.pedidas == [(3, OCT)]
    assert datos.estadisticas == estadisticas_de_octubre() and not datos.estadisticas_no_disponibles


def test_si_estadisticas_no_contesta_el_informe_sale_igual_con_la_nota(mundo, caplog):
    generar = con_estadisticas(mundo, EstadisticasFake(caido=True))
    informe = generar.ejecutar(GenerarInformeInputDTO(3, OCT, enviar=False))
    (datos,) = generar.maquetador.maquetados
    assert informe.id is not None  # el informe, igual
    assert datos.estadisticas is None and datos.estadisticas_no_disponibles
    assert "sin estadísticas: de prueba" in caplog.text


def test_sin_el_port_ni_seccion_ni_nota(mundo):
    _, generar, _, _ = mundo
    generar.ejecutar(GenerarInformeInputDTO(3, OCT, enviar=False))
    (datos,) = generar.maquetador.maquetados
    assert datos.estadisticas is None and not datos.estadisticas_no_disponibles
