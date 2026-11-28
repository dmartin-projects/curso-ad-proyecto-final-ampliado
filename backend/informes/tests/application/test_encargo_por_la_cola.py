"""El informe por la cola (módulo 122) con fakes: encargar, recibir (el inbox), el barrido (el timeout de la saga) y la
compensación. Ni RabbitMQ, ni base de datos."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from core.domain.vo.mes import Mes
from core.tests.fakes.publicador_eventos_fake import PublicadorEventosFake
from core.tests.fakes.reloj_fake import RelojFake
from core.tests.fakes.unidad_de_trabajo_fake import UnidadDeTrabajoFake
from informes.application.barrer_encargos_use_case.barrer_encargos_use_case import BarrerEncargosUseCase
from informes.application.barrer_encargos_use_case.dtos.barrer_encargos_input_dto import BarrerEncargosInputDTO
from informes.application.confirmar_encargos_use_case.confirmar_encargos_use_case import ConfirmarEncargosUseCase
from informes.application.confirmar_encargos_use_case.dtos.confirmar_encargos_input_dto import (
    ConfirmarEncargosInputDTO,
)
from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.application.encargar_informe_use_case.encargar_informe_use_case import EncargarInformeUseCase
from informes.application.recibir_maquetacion_use_case.dtos.respuesta_de_maquetacion_input_dto import (
    RespuestaDeMaquetacionInputDTO,
)
from informes.application.recibir_maquetacion_use_case.dtos.resultado_de_recepcion import ResultadoDeRecepcion as R
from informes.application.recibir_maquetacion_use_case.recibir_maquetacion_use_case import RecibirMaquetacionUseCase
from informes.application.shared.encargador import Encargador
from informes.domain.enums.estado_del_informe import EstadoDelInforme as E
from informes.domain.events.informe_fallido_event import InformeFallidoEvent
from informes.domain.events.informe_generado_event import InformeGeneradoEvent
from informes.tests.fakes.datos_del_informe_fake import DatosDelInformeFake
from informes.tests.fakes.encargos_fake import EncargosFake, EntregasFake
from informes.tests.fakes.informe_command_repository_fake import InformeCommandRepositoryFake

OCT = Mes(2026, 10)
AHORA = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
TIMEOUT = 600


class Reloj(RelojFake):
    def avanzar(self, segundos):
        self._ahora += timedelta(seconds=segundos)


class Mundo:
    def __init__(self, intentos=2):
        self.informes, self.encargos, self.entregas = InformeCommandRepositoryFake(), EncargosFake(), EntregasFake()
        self.eventos, self.reloj = PublicadorEventosFake(), Reloj(date(2026, 11, 1), AHORA)
        self.uow = UnidadDeTrabajoFake(self.informes, self.encargos, self.eventos)
        encargador = Encargador(entregas=self.entregas, reloj=self.reloj, timeout=TIMEOUT)
        comunes = dict(informes=self.informes, datos=DatosDelInformeFake(), encargos=self.encargos)
        comunes |= dict(encargador=encargador, uow=self.uow, reloj=self.reloj)
        self.ids = (str(uuid.UUID(int=i)) for i in range(1, 100))
        self.encargar = EncargarInformeUseCase(**comunes, nuevo_id=lambda: next(self.ids))
        self.recibir = RecibirMaquetacionUseCase(
            **comunes, entregas=self.entregas, eventos=self.eventos, intentos=intentos
        )
        self.barrer = BarrerEncargosUseCase(**comunes, eventos=self.eventos, timeout=TIMEOUT, intentos=intentos)
        self.confirmar = ConfirmarEncargosUseCase(informes=self.informes, uow=self.uow)

    def informe(self):
        return self.informes.del_mes(1, OCT)

    def bien(self, trabajo, pdf=b"%PDF-1.7 informe"):
        """La respuesta buena del maquetador: el PDF ya subido a su clave."""
        clave = self.entregas.clave(1, OCT, trabajo)
        tamano, sha = self.entregas.subir(clave, pdf)
        return RespuestaDeMaquetacionInputDTO(trabajo, True, clave=clave, tamano=tamano, sha256=sha)


@pytest.fixture
def mundo():
    return Mundo()


def test_encargar_deja_pendiente_y_un_encargo_en_el_outbox(mundo):
    salida = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, usuario_id=7, enviar=True))
    informe = mundo.informe()
    assert salida.nuevo and informe.estado == E.PENDIENTE and informe.trabajo_id == salida.trabajo_id
    [encargo] = mundo.encargos.enviados
    assert (encargo.trabajo_id, encargo.intento, encargo.generado_en) == (salida.trabajo_id, 1, AHORA)
    assert encargo.caduca_en == AHORA + timedelta(seconds=TIMEOUT)
    assert encargo.entrega.clave == mundo.entregas.clave(1, OCT, salida.trabajo_id)


def test_con_uno_en_curso_no_sale_otro(mundo):
    """La coordinadora relanzada o una tarea entregada dos veces: el mismo trabajo, un solo encargo."""
    primero = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, enviar=False))
    otro = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, usuario_id=7, enviar=True))
    assert not otro.nuevo and otro.trabajo_id == primero.trabajo_id and len(mundo.encargos.enviados) == 1
    assert mundo.informe().enviar_al_terminar  # lo de mandarlo por email sí se suma


def test_confirmar_pasa_a_encargado(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    assert mundo.confirmar.ejecutar(ConfirmarEncargosInputDTO((t, "otro"))) == 1
    assert mundo.informe().estado == E.ENCARGADO
    assert mundo.confirmar.ejecutar(ConfirmarEncargosInputDTO((t,))) == 0  # ya estaba


def test_la_respuesta_buena_deja_el_informe_listo_y_la_repetida_se_descarta(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, usuario_id=7, enviar=True)).trabajo_id
    respuesta = mundo.bien(t)
    assert mundo.recibir.ejecutar(respuesta) == R.ACEPTADA
    informe = mundo.informe()
    assert informe.estado == E.LISTO and informe.archivo == respuesta.clave and informe.generado_por_id == 7
    [generado] = mundo.eventos.de_tipo(InformeGeneradoEvent)
    assert generado.enviar is True
    assert mundo.recibir.ejecutar(respuesta) == R.DESCARTADA  # el inbox: la segunda, nada
    assert len(mundo.eventos.de_tipo(InformeGeneradoEvent)) == 1


def test_una_respuesta_de_otro_trabajo_se_descarta(mundo):
    mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT))
    assert mundo.recibir.ejecutar(mundo.bien(str(uuid.uuid4()))) == R.DESCARTADA
    assert mundo.informe().estado == E.PENDIENTE


def test_no_se_da_por_bueno_lo_que_solo_se_cuenta(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    falsa = RespuestaDeMaquetacionInputDTO(t, True, clave=mundo.entregas.clave(1, OCT, t), tamano=3, sha256="0" * 64)
    assert mundo.recibir.ejecutar(falsa) == R.FALLIDA  # no hay nada subido
    assert "la entrega no cuadra" in mundo.informe().motivo


def test_una_respuesta_con_otra_clave_no_vale(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    buena = mundo.bien(t)
    otra = RespuestaDeMaquetacionInputDTO(t, True, clave="tickets/1/otro.pdf", tamano=buena.tamano, sha256=buena.sha256)
    assert mundo.recibir.ejecutar(otra) == R.FALLIDA and "otra clave" in mundo.informe().motivo


def test_un_fallo_que_no_se_puede_reintentar_compensa(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, usuario_id=7)).trabajo_id
    assert mundo.recibir.ejecutar(RespuestaDeMaquetacionInputDTO(t, False, motivo="color")) == R.FALLIDA
    assert mundo.informe().estado == E.FALLIDO
    [fallo] = mundo.eventos.de_tipo(InformeFallidoEvent)
    assert (fallo.pedido_por_id, fallo.motivo, fallo.entrega) == (7, "color", mundo.entregas.clave(1, OCT, t))


def test_un_fallo_reintentable_se_reenvia_mientras_queden_intentos(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    fallo = RespuestaDeMaquetacionInputDTO(t, False, motivo="subida", reintentable=True)
    assert mundo.recibir.ejecutar(fallo) == R.REENVIADA
    assert [e.intento for e in mundo.encargos.enviados] == [1, 2] and mundo.informe().estado == E.PENDIENTE
    assert mundo.recibir.ejecutar(fallo) == R.FALLIDA  # sin intentos


def test_el_barrido_reenvia_y_luego_da_por_fallido(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    assert mundo.barrer.ejecutar(BarrerEncargosInputDTO()).reenviados == ()  # aún no ha vencido
    mundo.reloj.avanzar(TIMEOUT + 1)
    assert mundo.barrer.ejecutar(BarrerEncargosInputDTO()).reenviados == (t,)
    assert [e.intento for e in mundo.encargos.enviados] == [1, 2]
    mundo.reloj.avanzar(TIMEOUT + 1)
    assert mundo.barrer.ejecutar(BarrerEncargosInputDTO()).fallidos == (t,)
    assert mundo.informe().estado == E.FALLIDO and len(mundo.eventos.de_tipo(InformeFallidoEvent)) == 1


def test_la_respuesta_del_primer_intento_vale_despues_de_un_reenvio(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    mundo.reloj.avanzar(TIMEOUT + 1)
    mundo.barrer.ejecutar(BarrerEncargosInputDTO())
    assert mundo.recibir.ejecutar(mundo.bien(t)) == R.ACEPTADA  # la tardía del primero: el mismo trabajo
    assert mundo.recibir.ejecutar(mundo.bien(t)) == R.DESCARTADA  # la del segundo


def test_la_respuesta_de_una_subida_ya_sustituida_se_descarta_y_vale_la_siguiente(mundo):
    """Los PDF no son deterministas: si el trabajo se repite (un reenvío por timeout) antes de que Django lea la
    primera respuesta, la segunda subida cambia el objeto y la primera ya no cuadra. No es un fallo: se descarta, y
    vale la respuesta de la subida que está en la clave."""
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, usuario_id=7)).trabajo_id
    primera = mundo.bien(t, b"%PDF-1.7 generado a las 6:00")
    mundo.reloj.avanzar(TIMEOUT + 1)
    mundo.barrer.ejecutar(BarrerEncargosInputDTO())
    segunda = mundo.bien(t, b"%PDF-1.7 generado a las 6:10")  # la misma clave: sobrescribe la primera
    assert mundo.recibir.ejecutar(primera) == R.DESCARTADA
    assert mundo.recibir.ejecutar(segunda) == R.ACEPTADA and mundo.informe().estado == E.LISTO
    assert mundo.eventos.de_tipo(InformeFallidoEvent) == []


def test_lo_que_no_es_un_pdf_en_la_clave_si_es_un_fallo(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    assert mundo.recibir.ejecutar(mundo.bien(t, b"<html>no soy un PDF")) == R.FALLIDA
    assert "no es un PDF" in mundo.informe().motivo


def test_una_respuesta_despues_de_fallido_se_descarta(mundo):
    t = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    for _ in range(2):
        mundo.reloj.avanzar(TIMEOUT + 1)
        mundo.barrer.ejecutar(BarrerEncargosInputDTO())
    assert mundo.recibir.ejecutar(mundo.bien(t)) == R.DESCARTADA and mundo.informe().estado == E.FALLIDO


def test_regenerar_un_informe_listo_es_otro_trabajo_y_conserva_el_pdf_mientras(mundo):
    t1 = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT)).trabajo_id
    mundo.recibir.ejecutar(mundo.bien(t1))
    t2 = mundo.encargar.ejecutar(EncargarInformeInputDTO(1, OCT, usuario_id=7)).trabajo_id
    informe = mundo.informe()
    assert t2 != t1 and informe.estado == E.PENDIENTE and informe.archivo == mundo.entregas.clave(1, OCT, t1)
    assert mundo.recibir.ejecutar(mundo.bien(t2)) == R.ACEPTADA
    [_, segundo] = mundo.eventos.de_tipo(InformeGeneradoEvent)
    assert segundo.archivo_anterior == mundo.entregas.clave(1, OCT, t1)  # el viejo se borra al confirmar
