# eventos/infrastructure/relay/publicar_lote.py — el relay del outbox: el use case con sus métricas (módulos 85, 88 y
# 122)
from opentelemetry import metrics
from opentelemetry.instrumentation.utils import suppress_instrumentation

from eventos.application.publicar_pendientes_use_case.dtos.lote_publicado_output_dto import LotePublicadoOutputDTO
from eventos.application.publicar_pendientes_use_case.dtos.publicar_pendientes_input_dto import (
    PublicarPendientesInputDTO,
)
from eventos.domain.enums.destino import Destino
from eventos.infrastructure import container
from eventos.infrastructure.signals.eventos_signals import comandos_publicados

medidor = metrics.get_meter("gastos.eventos")
publicados = medidor.create_counter(
    "gastos.eventos.publicados",
    unit="{evento}",
    description="Mensajes del outbox publicados (destino: kafka o rabbitmq)",
)
retraso = medidor.create_histogram(
    "gastos.eventos.retraso",
    unit="s",
    description="Tiempo desde que se guarda el mensaje hasta que el broker lo confirma",
    explicit_bucket_boundaries_advisory=[0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300],
)


def publicar_lote(productor, *, tamano: int = 500, timeout: float = 30) -> int:
    """Publica en Kafka hasta `tamano` eventos pendientes, en orden de id. Devuelve cuántos ha publicado."""
    # Sin trazas para las consultas del relay: el sondeo se repite cada 0,5 s y cada consulta sería una traza nueva
    # en Tempo (172.800 al día, que llenarían la búsqueda y esconderían las de las peticiones). Lo que importa
    # del relay son los spans "publish", que crea el broker (suppress_instrumentation no los afecta) y que cuelgan
    # de la petición que hizo el cambio.
    with suppress_instrumentation():
        caso = container.publicar_pendientes(productor, timeout=timeout)
        lote = caso.ejecutar(PublicarPendientesInputDTO(tamano, Destino.KAFKA))
    return _medir(lote, Destino.KAFKA)


def publicar_comandos(conexion, *, usuario: str, tamano: int = 100, timeout: float = 10) -> int:
    """Módulo 122: publica en RabbitMQ hasta `tamano` comandos pendientes (con publisher confirms) y avisa de cuáles
    han salido (la signal comandos_publicados: quien los encargó pasa de PENDIENTE a ENCARGADO)."""
    with suppress_instrumentation():
        caso = container.publicar_comandos(conexion, usuario=usuario, timeout=timeout)
        lote = caso.ejecutar(PublicarPendientesInputDTO(tamano, Destino.RABBITMQ))
    if lote.eventos:
        # Ya confirmado y marcado (la transacción del lote terminó): un receptor que falla no deshace la publicación
        comandos_publicados.send_robust(
            sender=Destino.RABBITMQ, comandos=[(p.tipo, p.correlacion) for p in lote.eventos]
        )
    return _medir(lote, Destino.RABBITMQ)


def _medir(lote: LotePublicadoOutputDTO, destino: Destino) -> int:
    for p in lote.eventos:
        retraso.record((lote.cuando - p.creado).total_seconds(), {"topic": p.topic, "destino": str(destino)})
    publicados.add(len(lote.eventos), {"destino": str(destino)})
    return len(lote.eventos)
