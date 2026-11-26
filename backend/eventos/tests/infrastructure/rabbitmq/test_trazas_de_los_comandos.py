"""La ida por la cola con su traza (módulo 124), contra RabbitMQ de verdad y con OpenTelemetry en memoria: el encargo
guarda en el outbox el traceparent de quien lo pidió (en la misma transacción) y el relay, más tarde y en otro proceso,
lo publica como hijo de esa traza y pone el suyo en las cabeceras del mensaje: el maquetador colgará de él."""

from opentelemetry import trace

from conftest import HogarFactory
from core.domain.vo.mes import Mes
from eventos.infrastructure.relay.publicar_lote import publicar_comandos
from eventos.models import EventoPendiente as EventoPendienteModel
from eventos.tests.infrastructure.rabbitmq.broker import conectar, esperar
from eventos.tests.infrastructure.rabbitmq.test_comandos_rabbitmq import encargar  # noqa: F401 — fixture
from informes.application.encargar_informe_use_case.dtos.encargar_informe_input_dto import EncargarInformeInputDTO
from informes.tests.infrastructure.test_trazas_entre_servicios import de_la_traza, partes

tracer = trace.get_tracer("pruebas")
OCT = Mes(2026, 10)


def test_el_encargo_cuelga_de_quien_lo_pidio_y_su_traceparent_va_en_el_mensaje(
    vhost,
    encargar,  # noqa: F811
    telemetria,
):
    hogar = HogarFactory()
    with tracer.start_as_current_span("POST informes") as peticion:
        salida = encargar.ejecutar(EncargarInformeInputDTO(hogar.pk, OCT))
    traza = f"{peticion.get_span_context().trace_id:032x}"
    [fila] = EventoPendienteModel.objects.filter(destino="rabbitmq")
    assert partes(fila.traceparent)[0] == traza  # guardado con el mensaje, en la misma transacción

    c = conectar("gastos-comandos", vhost)
    assert publicar_comandos(c, usuario="gastos-comandos") == 1  # el relay, más tarde y en otro proceso
    c.release()

    m = esperar("maquetador.encargos", vhost, usuario="maquetador")
    traza_del_mensaje, padre = partes(m.properties["application_headers"]["traceparent"])
    [publicacion] = [s for s in de_la_traza(telemetria, traza) if s.name == "publish maquetador.encargos"]
    assert traza_del_mensaje == traza and f"{publicacion.context.span_id:016x}" == padre
    assert publicacion.kind is trace.SpanKind.PRODUCER
    assert publicacion.attributes["messaging.message.conversation_id"] == salida.trabajo_id
    clave = next(k for k in telemetria.metrica("gastos.camino.cliente.duracion") if ("gastos.camino", "amqp") in k)
    assert dict(clave)["gastos.destino"] == "maquetador.encargos" and dict(clave)["resultado"] == "ok"
