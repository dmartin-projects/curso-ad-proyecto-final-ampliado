# asistente/infrastructure/mcp/pool.py — un cliente MCP abierto por servidor, reutilizado (módulo 104)
"""El agente es síncrono (corre en un hilo del worker); el SDK de MCP, asíncrono. El pool tiene UN bucle de asyncio
en un hilo propio, y en él un `Client` abierto por servidor: la conexión HTTP (TLS, keep-alive) y el `server/discover`
(la versión y las capacidades del servidor) se hacen una vez, no en cada llamada. El protocolo no tiene sesión: lo que
se reutiliza es ese objeto del SDK. Las llamadas llegan desde cualquier hilo con
`run_coroutine_threadsafe` y esperan su resultado con un tiempo máximo.

Si un cliente falla, se cierra y se olvida: la siguiente llamada abre otro.

Cada `Client` lo abre y lo cierra UNA tarea suya (`_Conexion`): el SDK usa anyio, que no deja salir de un *cancel
scope* desde otra tarea que la que entró. Si se abriera con `__aenter__()` en la llamada y se cerrara con `__aexit__()`
desde `cerrar()`, anyio lanzaría `RuntimeError: Attempted to exit cancel scope in a different task…`, y ese error
taparía el de la operación que hubiera fallado.
"""

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

logger = logging.getLogger(__name__)


class PoolMCP:
    def __init__(self, crear_http: Callable[[str, str], httpx2.AsyncClient] | None = None):
        """`crear_http(url, token)`: el cliente HTTP de cada servidor (en los tests, uno con un ASGITransport)."""
        self.crear_http = crear_http or _http
        self._clientes: dict[str, _Conexion] = {}  # solo se toca desde el hilo del bucle
        self._bucle: asyncio.AbstractEventLoop | None = None
        self._cerrojo = threading.Lock()

    def ejecutar(self, url: str, token: str, operacion: Callable[[Client], Awaitable[Any]], timeout: float) -> Any:
        futuro = asyncio.run_coroutine_threadsafe(self._con_cliente(url, token, operacion), self._en_marcha())
        try:
            return futuro.result(timeout)
        except TimeoutError:
            futuro.cancel()
            raise

    def cerrar(self) -> None:
        if self._bucle is not None:
            asyncio.run_coroutine_threadsafe(self._cerrar_todos(), self._bucle).result(10)

    def _en_marcha(self) -> asyncio.AbstractEventLoop:
        with self._cerrojo:
            if self._bucle is None:
                self._bucle = asyncio.new_event_loop()
                threading.Thread(target=self._bucle.run_forever, name="pool-mcp", daemon=True).start()
            return self._bucle

    async def _con_cliente(self, url: str, token: str, operacion) -> Any:
        conexion = self._clientes.get(url)
        if conexion is None:
            # Sin un await entre mirar y guardar: todas las corrutinas corren en este bucle, así que dos preguntas a
            # la vez comparten la conexión en lugar de abrir dos clientes (y dejar uno sin cerrar)
            conexion = self._clientes[url] = _Conexion(url, self.crear_http(url, token))
        try:
            return await operacion(await conexion.cliente())
        except Exception:
            if self._clientes.get(url) is conexion:
                del self._clientes[url]  # la siguiente, con un cliente nuevo
            await conexion.cerrar()  # sus errores no salen de aquí: quien llama recibe el de la operación
            raise

    async def _cerrar_todos(self) -> None:
        conexiones, self._clientes = list(self._clientes.values()), {}
        await asyncio.gather(*(c.cerrar() for c in conexiones))


class _Conexion:
    """Un servidor y su `Client`. Lo abre y lo cierra siempre la misma tarea, `_vivir`; las llamadas lo usan desde las
    suyas (eso sí lo admite el SDK: las peticiones van con su id por el mismo `Client`)."""

    def __init__(self, url: str, http: httpx2.AsyncClient):
        bucle = asyncio.get_running_loop()
        self._abierto: asyncio.Future[Client] = bucle.create_future()
        self._fin = asyncio.Event()
        self._tarea = bucle.create_task(self._vivir(url, http), name=f"mcp {url}")

    async def cliente(self) -> Client:
        # shield: si a una llamada se le acaba el tiempo mientras se abre, la apertura sigue para las demás
        return await asyncio.shield(self._abierto)

    async def cerrar(self) -> None:
        self._fin.set()
        await asyncio.gather(self._tarea, return_exceptions=True)

    async def _vivir(self, url: str, http: httpx2.AsyncClient) -> None:
        try:
            async with http, Client(streamable_http_client(url, http_client=http)) as cliente:  # server/discover
                self._abierto.set_result(cliente)
                await self._fin.wait()
        except Exception as e:  # noqa: BLE001 — al abrir, para quien espera; al cerrar, solo al log
            if not self._abierto.done():
                self._abierto.set_exception(e)
            else:
                logger.warning("Error al cerrar el cliente MCP de %s: %s", url, type(e).__name__)


def _http(url: str, token: str) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=httpx2.Timeout(10.0, connect=5.0))
