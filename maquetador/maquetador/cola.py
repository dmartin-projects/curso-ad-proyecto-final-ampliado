# maquetador/cola.py — el consumidor de los encargos por RabbitMQ: `python -m maquetador.cola` (módulo 122)
#
# El código está en infrastructure/cola. Un proceso aparte del servidor gRPC (bulkhead): la ráfaga del día 1 no quita
# CPU a la vista previa, con una persona esperando, y cada uno tiene su tope de memoria. El `if __name__` no es un
# adorno: los procesos del pool de PDF se crean con "spawn" y vuelven a importar este módulo.
import asyncio
import logging
import signal

from maquetador.ajustes import Ajustes, ajustes
from maquetador.infrastructure import container
from maquetador.infrastructure.cola.consumidor import ConsumidorDeEncargos, registrar_metrica
from maquetador.infrastructure.telemetry import caducidad, telemetria
from maquetador.infrastructure.telemetry.registro import configurar_logs


async def servir(a: Ajustes) -> None:
    generador = container.generador()
    generador.calentar()
    consumidor = ConsumidorDeEncargos(a, container.atender_encargo)
    await consumidor.conectar()
    registrar_metrica(consumidor)
    parar = asyncio.Event()
    for senal in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(senal, parar.set)
    logging.getLogger(__name__).info(
        "Maquetador escuchando %s como %s (prefetch %s)",
        "maquetador.encargos",
        a.rabbitmq_usuario,
        a.prefetch or a.procesos,
    )
    try:
        await consumidor.escuchar(parar)
    finally:
        await consumidor.cerrar()
        generador.cerrar()


def main() -> None:
    configurar_logs()  # módulo 124: texto o JSON (LOG_FORMAT), con el trace_id y el trabajo_id
    if telemetria.configurar("maquetador-cola"):
        caducidad.registrar(ajustes().tls_dir)
    asyncio.run(servir(ajustes()))


if __name__ == "__main__":
    main()
