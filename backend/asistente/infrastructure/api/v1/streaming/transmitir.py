# asistente/infrastructure/api/v1/streaming/transmitir.py — de eventos del use case a Server-Sent Events (módulo 97)
"""event: tool
    data: {"nombre":"resumen_mes","texto":"Mirando el resumen del mes"}

    event: texto
    data: {"delta":"En septiembre gastasteis "}

    : latido                         ← un comentario, cada 15 s sin eventos

Un generador ASÍNCRONO: con ASGI, Django envía cada trozo en cuanto sale, y ninguna respuesta en curso ocupa un worker
mientras espera (el use case sí ocupa su hilo, casi lo que dura la respuesta). Con un generador SÍNCRONO, Django lo
consume ENTERO antes de enviar nada (y avisa): la respuesta llegaría de golpe al final. Con WSGI, además, cada
conversación abierta ocuparía un worker de principio a fin.
"""

import asyncio
import contextvars
import json
import logging
from collections.abc import AsyncIterator, Callable

from asgiref.sync import sync_to_async

from asistente.infrastructure.api.v1.streaming.emisor_sse import EmisorSSE
from core.domain.exceptions.dominio_exception import DominioException
from core.infrastructure.logging.request_id import request_id_var

logger = logging.getLogger(__name__)

LATIDO = 15.0  # segundos sin nada que enviar: los proxies (y los balanceadores) cortan las conexiones mudas
_FIN = object()


def evento(tipo: str, datos: dict) -> str:
    """Un evento SSE. El JSON en UNA línea: un salto de línea en `data` partiría el evento (json.dumps escribe los
    saltos de los textos como \\n)."""
    return f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False, default=str, separators=(',', ':'))}\n\n"


def transmitir(trabajo: Callable[[EmisorSSE], object], *, latido: float = LATIDO) -> AsyncIterator[str]:
    """Ejecuta `trabajo(emisor)` en un hilo y devuelve sus eventos, en SSE, según llegan.

    Si la persona se va (cierra la pestaña, pulsa "Detener" y el navegador corta la petición), Django cancela este
    generador (CancelledError en el `await`): el `finally` lo marca en el emisor y el use case para en su siguiente paso,
    sin pagar más vueltas del modelo.

    Una función normal que DEVUELVE el generador, y no un generador: la view la llama con la petición en curso, pero
    Django recorre la respuesta después, cuando el middleware ya ha restaurado el request_id (módulo 30). Así el
    contexto se copia ahora, y el trabajo (sus logs y el request_id del error que ve la persona) corre dentro de él.
    """
    contexto = contextvars.copy_context()
    peticion = request_id_var.get()

    async def generar() -> AsyncIterator[str]:
        cola: asyncio.Queue = asyncio.Queue()
        bucle = asyncio.get_running_loop()
        emisor = EmisorSSE(bucle, cola)

        async def correr():
            try:
                # thread_sensitive=True: el mismo hilo que el resto del código síncrono de ESTA petición (Django le da
                # uno en ASGI, sin tope común). La conexión a la base de datos se suelta antes de cada llamada al
                # modelo (LLMSinConexion): si no, quedaría ocupada y ociosa mientras el modelo habla
                await sync_to_async(trabajo, thread_sensitive=True)(emisor)
            except DominioException as e:  # módulo 98: una regla (la cuota se ha agotado desde que se comprobó)
                emisor.emitir("error", {"detalle": e.mensaje, "codigo": e.codigo})
            except Exception:
                logger.exception("Error en la respuesta en streaming")
                emisor.emitir("error", {"detalle": "Ha ocurrido un error inesperado.", "request_id": peticion})
            finally:
                # Por el MISMO camino que los eventos (el bucle, en orden): detrás de los que el hilo ya haya enviado
                bucle.call_soon(cola.put_nowait, _FIN)

        tarea = asyncio.create_task(correr(), context=contexto)  # sync_to_async lleva el contexto al hilo
        try:
            while True:
                try:
                    item = await asyncio.wait_for(cola.get(), timeout=latido)
                except TimeoutError:
                    yield ": latido\n\n"
                    continue
                if item is _FIN:
                    break
                yield evento(*item)
        finally:
            emisor.cancelar()  # ha terminado, o la persona se ha ido: el trabajo no debe seguir
            if not tarea.done():
                contexto.run(logger.info, "La persona se ha ido: se cancela la respuesta")

    return generar()
