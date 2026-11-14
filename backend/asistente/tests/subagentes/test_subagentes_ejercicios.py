"""Los ejercicios del 105: cancelar entre especialista y especialista, el tope de tokens de todo el análisis y uno a la
vez por persona y hogar."""

import uuid

import pytest
from django.core.cache import cache

from asistente.application.analizar_mes_use_case.analizar_mes_use_case import AnalizarMesUseCase
from asistente.application.analizar_mes_use_case.dtos.analizar_mes_input_dto import AnalizarMesInputDTO
from asistente.application.ports.i_control_de_analisis import IControlDeAnalisis
from asistente.domain.exceptions.analisis_en_curso_exception import AnalisisEnCursoException
from asistente.domain.vo.estado_del_asistente import APAGADO, EstadoDelAsistente
from asistente.infrastructure.cache.control_de_analisis_en_cache import ControlDeAnalisisEnCache
from asistente.tests.fakes.avisos_de_progreso_fake import AvisosDeProgresoFake
from asistente.tests.fakes.consultas_de_finanzas_fake import resumen
from asistente.tests.fakes.consumo_repositorio_fake import ConsumoRepositorioFake
from asistente.tests.fakes.conversacion_command_repository_fake import ConversacionCommandRepositoryFake
from asistente.tests.fakes.llm_fake import LLMFake
from asistente.tests.fakes.mundo import ANA, HOGAR, SEPTIEMBRE, membresias, reloj
from asistente.tests.fakes.tarifas_fake import TarifasFake
from asistente.tests.subagentes.test_subagentes import TAREA, montar, pedir
from core.tests.fakes.unidad_de_trabajo_fake import UnidadDeTrabajoFake


class ControlFake(IControlDeAnalisis):
    def __init__(self, cancelar_tras: int | None = None):
        self.en_curso: dict = {}
        self.consultas, self.cancelar_tras = 0, cancelar_tras

    def empezar(self, usuario_id, hogar_id, tarea):
        if (usuario_id, hogar_id) in self.en_curso:
            return self.en_curso[(usuario_id, hogar_id)] == tarea
        self.en_curso[(usuario_id, hogar_id)] = tarea
        return True

    def renovar(self, usuario_id, hogar_id, tarea):
        self.en_curso[(usuario_id, hogar_id)] = tarea

    def terminar(self, usuario_id, hogar_id, tarea):
        if self.en_curso.get((usuario_id, hogar_id)) == tarea:
            del self.en_curso[(usuario_id, hogar_id)]

    def cancelar(self, usuario_id, tarea):
        self.cancelar_tras = 0

    def cancelado(self, usuario_id, tarea):
        self.consultas += 1
        return self.cancelar_tras is not None and self.consultas > self.cancelar_tras


def analisis(mundo, control, max_tokens=None, especialistas=2, estado=None):
    mundo.finanzas.resumenes[(HOGAR, SEPTIEMBRE)] = resumen(SEPTIEMBRE, gastos="776.59")
    encargos = [LLMFake.llamar("especialista_gastos", encargo=f"Encargo número {i}") for i in range(especialistas)]
    trabajo = [LLMFake.llamar("resumen_mes", mes="2026-09"), LLMFake.responder("776,59 €.")] * especialistas
    avisos, consumos = AvisosDeProgresoFake(), ConsumoRepositorioFake()
    caso = AnalizarMesUseCase(
        crear_orquestador=lambda obs: montar(mundo, [*encargos, LLMFake.responder("Informe.")], trabajo, obs)[0],
        conversaciones=ConversacionCommandRepositoryFake(),
        membresias=membresias(),
        avisos=avisos,
        consumos=consumos,
        tarifas=TarifasFake(),
        reloj=reloj(),
        uow=UnidadDeTrabajoFake(),
        control=control,
        max_tokens=max_tokens,
        estado=estado,
    )
    return caso.ejecutar(AnalizarMesInputDTO(ANA, HOGAR, "2026-09", TAREA)), avisos, consumos


def test_cancelado_para_antes_del_siguiente_especialista_y_lo_gastado_se_anota(mundo):
    control = ControlFake(cancelar_tras=1)  # la persona cancela mientras trabaja el primero
    conversacion, avisos, consumos = analisis(mundo, control)
    assert conversacion is None
    assert avisos.pasos == ["Repartiendo el trabajo", "Analizando el gasto", "Listo: el gasto", "Análisis cancelado."]
    assert avisos.avisos[-1][3]["estado"] == "cancelado"
    assert consumos.consumos  # el orquestador y el primer especialista ya se habían pagado
    assert control.en_curso == {}  # y se puede pedir otro


def test_el_tope_de_tokens_cuenta_al_orquestador_y_a_los_especialistas(mundo):
    # Con LLMFake, una tool call son 110 tokens y una respuesta 120: tras el primer especialista, 110 + 110 + 120 = 340
    conversacion, avisos, _ = analisis(mundo, ControlFake(), max_tokens=300)
    assert conversacion is None
    assert avisos.avisos[-1][3] == {
        "estado": "fallido",
        "paso": "El análisis ha llegado a su tope de tokens sin terminar.",
    }


def test_sin_tope_ni_cancelacion_termina(mundo):
    conversacion, avisos, _ = analisis(mundo, ControlFake(), max_tokens=10_000)
    assert conversacion is not None and avisos.avisos[-1][3]["estado"] == "terminado"


def test_dos_a_la_vez_no_y_al_terminar_si():
    control = ControlFake()
    mes, _ = pedir(control=control)
    pedir(control=control)  # el mismo POST otra vez (un reintento de red, la misma tarea): no es otro análisis
    with pytest.raises(AnalisisEnCursoException):
        pedir(control=control, tarea=str(uuid.uuid4()))
    control.terminar(ANA, HOGAR, TAREA)
    pedir(control=control, tarea=str(uuid.uuid4()))


def test_el_control_en_la_cache_de_cada_persona():
    cache.clear()
    control = ControlDeAnalisisEnCache()
    assert control.empezar(7, 3, "a") is True
    assert control.empezar(7, 3, "b") is False  # la misma persona, el mismo hogar
    assert control.empezar(8, 3, "c") is True  # otra persona
    assert control.empezar(7, 3, "a") is True  # la misma tarea: idempotente
    control.terminar(7, 3, "b")  # una tarea que no tiene el cerrojo no lo suelta
    assert control.empezar(7, 3, "d") is False
    control.terminar(7, 3, "a")
    assert control.empezar(7, 3, "d") is True
    control.cancelar(8, "a")  # alguien que sabe el id de la tarea de otro: no le afecta
    assert (control.cancelado(7, "a"), control.cancelado(8, "a")) == (False, True)


def test_si_no_se_puede_encolar_el_cerrojo_se_suelta(monkeypatch):
    from asistente.tests.subagentes import test_subagentes

    class Caido(test_subagentes.ProgramadorFake):
        def programar(self, *args):
            raise ConnectionError("RabbitMQ no responde")

    monkeypatch.setattr(test_subagentes, "ProgramadorFake", Caido)
    control = ControlFake()
    with pytest.raises(ConnectionError):
        pedir(control=control)
    assert control.en_curso == {}  # se puede volver a pedir ya, no dentro de cinco minutos


def test_el_cerrojo_se_renueva_al_empezar_la_tarea():
    """La tarea pudo esperar en la cola: el cerrojo cuenta desde que empieza (aunque ya hubiera caducado)."""
    cache.clear()
    control = ControlDeAnalisisEnCache()
    control.renovar(9, 3, "e")  # en la petición caducó; al empezar, vuelve a ser suyo
    assert control.empezar(9, 3, "f") is False


def test_apagado_mientras_esperaba_en_la_cola_ni_empieza(mundo):
    """107, ejercicio 1: el interruptor no solo para lo nuevo; lo ya encolado lo mira al arrancar."""

    class Apagado:
        def estado(self):
            return EstadoDelAsistente(False, APAGADO)

    control = ControlFake()
    control.empezar(ANA, HOGAR, TAREA)  # lo cogió la petición
    conversacion, avisos, consumos = analisis(mundo, control, estado=Apagado())
    assert conversacion is None and consumos.consumos == []  # ni una llamada al modelo
    assert avisos.avisos[-1][3] == {"estado": "fallido", "paso": f"El asistente no está disponible ({APAGADO})."}
    assert control.en_curso == {}  # y el cerrojo, suelto
