"""El handler de la Lambda (módulo 86b): con partial batch response, solo vuelven a la cola los mensajes que fallan."""

import json

import pytest

from tickets.infrastructure.ia.configuracion_ia_exception import ConfiguracionIAException
from tickets.infrastructure.lambda_ import handler


def _evento(*cuerpos):
    return {"Records": [{"messageId": f"m{i}", "body": c} for i, c in enumerate(cuerpos)]}


class _UseCase:
    """Cada ticket hace lo que diga RESPUESTAS: devolver un estado o lanzar."""

    def __init__(self, respuestas):
        self.respuestas, self.pedidos = respuestas, []

    def ejecutar(self, entrada):
        self.pedidos.append(entrada.ticket_id)
        r = self.respuestas[entrada.ticket_id]
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def use_case(monkeypatch):
    def montar(respuestas):
        uc = _UseCase(respuestas)
        monkeypatch.setattr(handler.container, "leer_ticket_en_remoto", lambda: uc)
        return uc

    return montar


def test_solo_vuelven_a_la_cola_los_que_fallan(use_case):
    uc = use_case({1: "procesado", 2: ConnectionError("la API no responde"), 3: "revisar"})
    evento = _evento(*(json.dumps({"ticket_id": i}) for i in (1, 2, 3)))

    assert handler.manejar(evento) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert uc.pedidos == [1, 2, 3]  # el fallo del segundo no impide leer el tercero


def test_un_mensaje_mal_formado_falla_sin_tocar_nada(use_case):
    uc = use_case({})
    respuesta = handler.manejar(_evento("no es json", json.dumps({"otro": 1}), json.dumps({"ticket_id": "x"})))
    assert respuesta == {"batchItemFailures": [{"itemIdentifier": f"m{i}"} for i in range(3)]}
    assert uc.pedidos == []


def test_sin_configuracion_de_la_ia_el_ticket_va_a_error_y_el_mensaje_no_se_repite(use_case, monkeypatch):
    use_case({5: ConfiguracionIAException()})
    entregas = []

    class _Api:
        def entregar(self, ticket_id, **campos):
            entregas.append((ticket_id, campos))
            return "error"

    monkeypatch.setattr(handler.container, "api_de_tickets", _Api)
    assert handler.manejar(_evento(json.dumps({"ticket_id": 5}))) == {"batchItemFailures": []}
    assert entregas == [(5, {"texto": "", "fallo": str(ConfiguracionIAException())})]


def test_sin_configuracion_de_la_ia_y_la_api_caida_solo_vuelve_ese_mensaje(use_case, monkeypatch):
    uc = use_case({5: ConfiguracionIAException(), 6: "procesado"})

    class _ApiCaida:
        def entregar(self, ticket_id, **campos):
            raise ConnectionError("la API no responde")

    monkeypatch.setattr(handler.container, "api_de_tickets", _ApiCaida)
    evento = _evento(json.dumps({"ticket_id": 5}), json.dumps({"ticket_id": 6}))
    assert handler.manejar(evento) == {"batchItemFailures": [{"itemIdentifier": "m0"}]}
    assert uc.pedidos == [5, 6]  # el fallo de la entrega no impide leer el siguiente


class _Contexto:
    """El de la Lambda: cuánto tiempo le queda a la invocación, según lo que ya se ha leído."""

    def __init__(self, uc, restante_ms):
        self.uc, self.restante_ms = uc, restante_ms

    def get_remaining_time_in_millis(self):
        return self.restante_ms[len(self.uc.pedidos)]


def test_sin_tiempo_para_otro_ticket_el_resto_vuelve_a_la_cola_sin_leerse(use_case, settings):
    settings.IA_TIMEOUT = 30  # el peor caso de un ticket: 30 s de la IA + 15 s de margen
    uc = use_case({1: "procesado", 2: "procesado", 3: "procesado"})
    contexto = _Contexto(uc, [120_000, 50_000, 40_000])
    evento = _evento(*(json.dumps({"ticket_id": i}) for i in (1, 2, 3)))

    assert handler.manejar(evento, contexto) == {"batchItemFailures": [{"itemIdentifier": "m2"}]}
    assert uc.pedidos == [1, 2]  # el tercero no se empieza: un timeout devolvería también los dos ya leídos
