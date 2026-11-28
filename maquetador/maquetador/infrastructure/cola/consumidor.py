# maquetador/infrastructure/cola/consumidor.py — adapter de entrada: los encargos por RabbitMQ (módulo 122)
#
# La segunda puerta del maquetador (la primera es gRPC), sobre el mismo caso de uso. Con aio-pika, en el mismo modelo
# que el servidor gRPC: un event loop que reparte y un pool de procesos que maqueta (el GIL no deja hacerlo en hilos).
#
# Por cada encargo, en este orden:
# 1. Quién lo manda: el user_id, que RabbitMQ comprobó al publicarlo, tiene que ser un emisor permitido
#    (gastos-comandos). La copia de un reintento la publica el propio maquetador (user_id maquetador) y lleva el emisor
#    original en x-emisor, que solo pudo poner él.
# 2. Que se entienda: tipo, versión del esquema, sin caducar (x-caduca), reply_to permitido y un cuerpo que se lee.
#    Si no, a la DLQ (reject sin requeue: la política de la cola lo lleva a maquetador.encargos.dlq) y sin contestar.
# 3. Maquetar y subir (AtenderEncargoUseCase). Datos que no valen o una URL no permitida: MaquetacionFallida (no
#    reintentable) y a la DLQ (el mensaje venenoso, para mirarlo). Una subida que falla por la red o un 5xx: a una cola
#    de espera (5 s, 30 s, 5 min: TTL + dead-letter de vuelta a la cola), y agotadas, MaquetacionFallida (reintentable:
#    con otro encargo puede salir) y a la DLQ.
# 4. Contestar con publisher confirms (InformeMaquetado, al reply_to, con el correlation_id) y SOLO DESPUÉS el ack del
#    encargo. Si cae entre las dos, RabbitMQ lo entrega otra vez y se repite entero: al menos una vez, e idempotente
#    por la clave del trabajo (application/atender_encargo_use_case).
# Un error que no se espera (un fallo del código) devuelve el encargo a la cola: el delivery-limit de la quorum queue
# lo acaba llevando a la DLQ si se repite. Con reject: desde RabbitMQ 4.3, un nack con requeue no cuenta para el límite
# (y el encargo volvería para siempre); un reject con requeue, sí.
#
# Lo que se ve desde fuera (módulo 124): el span de cada encargo, hijo del de la publicación del relay de Django (el
# traceparent de las cabeceras), y el de la publicación de la respuesta, su hijo, cuyo traceparent viaja en las
# cabeceras de la respuesta: Django la procesa en la misma traza. Los logs, con el trabajo_id (el correlation_id). Y
# el RED de los dos lados: el encargo (servidor) y la respuesta (cliente), con red.py.
import asyncio
import logging
import ssl
from collections.abc import Callable
from datetime import UTC, datetime

import aio_pika
from aio_pika.abc import AbstractIncomingMessage
from opentelemetry import metrics, propagate, trace
from opentelemetry.metrics import Observation
from opentelemetry.trace import SpanKind

from maquetador.ajustes import Ajustes
from maquetador.application.atender_encargo_use_case.i_atender_encargo_use_case import IAtenderEncargoUseCase
from maquetador.domain.exceptions.datos_invalidos_exception import DatosInvalidosException
from maquetador.domain.exceptions.entrega_no_permitida_exception import EntregaNoPermitidaException
from maquetador.domain.exceptions.idioma_no_soportado_exception import IdiomaNoSoportadoException
from maquetador.domain.exceptions.subida_fallida_exception import SubidaFallidaException
from maquetador.infrastructure.cola import mensajes
from maquetador.infrastructure.security.firma_de_encargos import CABECERA, FirmaNoValidaException, VerificadorDeFirmas
from maquetador.infrastructure.telemetry import red
from maquetador.infrastructure.telemetry.registro import con_trabajo

logger = logging.getLogger(__name__)
tracer = trace.get_tracer("maquetador.cola")
medidor = metrics.get_meter("maquetador.cola")
atendidos = medidor.create_counter("maquetador.encargos", unit="{mensaje}", description="Encargos, por resultado")

ENCARGOS = "maquetador.encargos"
ENCARGOS_DLQ = "maquetador.encargos.dlq"
REINTENTOS = "maquetador.reintentos"
MEDIR_CADA = 30.0  # s: la profundidad de la DLQ


def contexto_tls(ca) -> ssl.SSLContext:
    """Solo nuestra CA, el nombre comprobado (create_default_context lo trae; aiormq pasa el host como server_hostname)
    y TLS 1.3, como el broker."""
    contexto = ssl.create_default_context(cafile=str(ca))
    contexto.minimum_version = ssl.TLSVersion.TLSv1_3
    return contexto


class ConsumidorDeEncargos:
    def __init__(
        self,
        a: Ajustes,
        atender: Callable[[], IAtenderEncargoUseCase],
        *,
        ahora: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.a, self.atender, self.ahora = a, atender, ahora
        self.conexion = self.canal = self.cola = self.respuestas = self.reintentos = None
        self.en_dlq: int | None = None
        self.firmas = (  # ejercicio 1
            VerificadorDeFirmas.desde_archivo(a.firmantes, emisores=a.emisores_de_firma)
            if a.firmantes is not None
            else None
        )

    # ── Conexión ──
    async def conectar(self) -> None:
        if self.a.rabbitmq_contrasena is None:
            raise RuntimeError("Falta MAQUETADOR_RABBITMQ_CONTRASENA (en desarrollo: infra/rabbitmq/definiciones.py)")
        self.conexion = await aio_pika.connect_robust(
            host=self.a.rabbitmq_host,
            port=self.a.rabbitmq_puerto,
            login=self.a.rabbitmq_usuario,
            password=self.a.rabbitmq_contrasena.get_secret_value(),
            virtualhost=self.a.rabbitmq_vhost,
            ssl=True,
            ssl_context=contexto_tls(self.a.tls_dir / "ca.crt"),
            client_properties={"connection_name": "maquetador"},
        )
        self.canal = await self.conexion.channel(publisher_confirms=True)
        await self.canal.set_qos(prefetch_count=self.a.prefetch or self.a.procesos)
        # Declaraciones PASIVAS: comprueban que existe lo que las definiciones crearon. Con `configure ^$` no puede
        # crear ni borrar nada (y si la topología no está, mejor no arrancar que crear una cola sin su DLX)
        self.cola = await self.canal.get_queue(ENCARGOS, ensure=True)
        # Se contesta al exchange del mismo nombre que el reply_to (direct, a su cola): uno por cola permitida
        self.respuestas = {n: await self.canal.get_exchange(n, ensure=True) for n in sorted(self.a.responder_a)}
        self.reintentos = await self.canal.get_exchange(REINTENTOS, ensure=True)

    async def escuchar(self, parar: asyncio.Event) -> None:
        etiqueta = await self.cola.consume(self.procesar)
        try:
            while not parar.is_set():
                await self.medir_dlq()
                try:
                    await asyncio.wait_for(parar.wait(), MEDIR_CADA)
                except TimeoutError:
                    continue
        finally:
            await self.cola.cancel(etiqueta)  # deja de recibir; los que están en curso terminan (o vuelven)

    async def cerrar(self) -> None:
        if self.conexion is not None:
            await self.conexion.close()

    async def medir_dlq(self) -> int:
        cola = await self.canal.declare_queue(ENCARGOS_DLQ, passive=True)
        self.en_dlq = cola.declaration_result.message_count
        return self.en_dlq

    def observar(self, _opciones):
        if self.en_dlq is not None:
            yield Observation(self.en_dlq, {"cola": ENCARGOS_DLQ})

    # ── Un encargo ──
    async def procesar(self, m: AbstractIncomingMessage) -> str:
        madre = propagate.extract({k: str(v) for k, v in (m.headers or {}).items()})
        with (
            con_trabajo(m.correlation_id),
            red.medir(red.SERVIDOR, red.AMQP, m.type or "desconocido") as medida,
            tracer.start_as_current_span(
                f"process {ENCARGOS}",
                context=madre,
                kind=SpanKind.CONSUMER,
                attributes={
                    "messaging.system": "rabbitmq",
                    "messaging.operation.type": "process",
                    "messaging.destination.name": ENCARGOS,
                    "messaging.message.id": m.message_id or "",
                    "messaging.message.conversation_id": m.correlation_id or "",
                },
            ) as span,
        ):
            try:
                resultado = await self._procesar(m)
            except Exception:
                logger.exception("Encargo %s: error inesperado; vuelve a la cola", m.message_id)
                await m.reject(requeue=True)  # no nack: desde la 4.3 no cuenta para el delivery-limit
                resultado = "devuelto"
            span.set_attribute("gastos.resultado", resultado)
            if resultado != "maquetado":  # dlq, reintento o devuelto: el encargo no salió a la primera
                medida.error = resultado
        atendidos.add(1, {"resultado": resultado})
        return resultado

    async def _procesar(self, m: AbstractIncomingMessage) -> str:
        cabeceras = m.headers or {}
        emisor = self.emisor(m)
        if emisor is None:
            return await self._a_la_dlq(m, f"publicado por {m.user_id!r}, que no puede encargar")
        if m.type != mensajes.ENCARGO:
            return await self._a_la_dlq(m, f"tipo {m.type!r}")
        if (motivo := self._firma(m)) is not None:  # ejercicio 1
            return await self._a_la_dlq(m, motivo)
        version = str(cabeceras.get("x-version-esquema", ""))
        if version not in mensajes.VERSIONES:
            return await self._a_la_dlq(m, f"versión del esquema {cabeceras.get('x-version-esquema')!r}")
        if m.reply_to not in self.a.responder_a:
            return await self._a_la_dlq(m, f"reply_to {m.reply_to!r} no permitido")
        try:
            encargo = mensajes.leer_encargo(m.body, m.correlation_id)
        except mensajes.MensajeNoValidoException as e:
            return await self._a_la_dlq(m, str(e))
        if (caduca := mensajes.caduca(encargo, version, cabeceras)) and self.ahora() > caduca:
            return await self._a_la_dlq(m, "caducado: quien lo encargó ya lo habrá reenviado o dado por fallido")
        try:
            entrada = mensajes.a_atender(encargo)
            # El use case es síncrono y espera a su proceso del pool: en un hilo, para no parar el event loop
            entregado = await asyncio.to_thread(self.atender().ejecutar, entrada)
        except (DatosInvalidosException, IdiomaNoSoportadoException, EntregaNoPermitidaException) as e:
            await self._contestar(m, mensajes.FALLIDA, mensajes.fallida(encargo.trabajo_id, str(e), reintentable=False))
            return await self._a_la_dlq(m, str(e))
        except SubidaFallidaException as e:
            hecho = int(cabeceras.get("x-reintento", 0))
            if e.aqui and hecho < len(self.a.reintentos):
                return await self._reintentar(m, emisor, hecho)
            motivo = f"no se pudo subir el PDF: {e.motivo}"
            await self._contestar(m, mensajes.FALLIDA, mensajes.fallida(encargo.trabajo_id, motivo, reintentable=True))
            return await self._a_la_dlq(m, motivo)
        await self._contestar(m, mensajes.MAQUETADO, mensajes.maquetado(entregado))
        await m.ack()
        logger.info("Trabajo %s maquetado (%s bytes)", entregado.trabajo_id, entregado.tamano)
        return "maquetado"

    def emisor(self, m: AbstractIncomingMessage) -> str | None:
        """El emisor del encargo, o None si no es de nadie que pueda encargar."""
        if m.user_id in self.a.emisores:
            return m.user_id
        cabeceras = m.headers or {}
        original = cabeceras.get("x-emisor")
        if m.user_id == self.a.rabbitmq_usuario and cabeceras.get("x-reintento") and original in self.a.emisores:
            return str(original)  # una copia de un reintento: la publicó este servicio
        return None

    def _firma(self, m: AbstractIncomingMessage) -> str | None:
        """Ejercicio 1: None si la firma vale (o no se pide ni llega); si no, el motivo."""
        firma = (m.headers or {}).get(CABECERA)
        if firma is None and not self.a.exigir_firma:
            return None
        if self.firmas is None:
            return "hay que comprobar la firma y no hay MAQUETADOR_FIRMANTES"
        try:
            self.firmas.comprobar(firma, m.body, tipo=m.type, correlation_id=m.correlation_id, message_id=m.message_id)
        except FirmaNoValidaException as e:
            return f"firma: {e}"
        return None

    async def _contestar(self, m: AbstractIncomingMessage, tipo: str, cuerpo: bytes) -> None:
        with (
            red.medir(red.CLIENTE, red.AMQP, tipo, destino=m.reply_to),
            tracer.start_as_current_span(
                f"publish {m.reply_to}",
                kind=SpanKind.PRODUCER,
                attributes={
                    "messaging.system": "rabbitmq",
                    "messaging.operation.type": "publish",
                    "messaging.destination.name": m.reply_to or "",
                    "messaging.message.conversation_id": m.correlation_id or "",
                    "gastos.mensaje.tipo": tipo,
                },
            ),
        ):
            await self._publicar_respuesta(m, tipo, cuerpo)

    async def _publicar_respuesta(self, m: AbstractIncomingMessage, tipo: str, cuerpo: bytes) -> None:
        cabeceras = {"x-version-esquema": "1"}
        propagate.inject(cabeceras)  # el traceparent del span de publicación: Django procesa la respuesta como su hija
        await self.respuestas[m.reply_to].publish(
            aio_pika.Message(
                cuerpo,
                content_type="application/json",
                content_encoding="utf-8",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                correlation_id=m.correlation_id,
                message_id=f"{m.message_id}.{tipo.rsplit('.', 1)[1]}",
                type=tipo,
                user_id=self.a.rabbitmq_usuario,  # RabbitMQ lo comprueba: Django sabe que es del maquetador
                headers=cabeceras,
            ),
            routing_key=m.reply_to,
            mandatory=True,  # sin cola detrás, una excepción (no un mensaje perdido)
        )

    async def _reintentar(self, m: AbstractIncomingMessage, emisor: str, hecho: int) -> str:
        espera = self.a.reintentos[hecho]
        await self.reintentos.publish(
            aio_pika.Message(
                m.body,
                content_type=m.content_type,
                content_encoding=m.content_encoding,
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                correlation_id=m.correlation_id,
                reply_to=m.reply_to,
                message_id=m.message_id,
                type=m.type,
                user_id=self.a.rabbitmq_usuario,
                headers={**(m.headers or {}), "x-reintento": hecho + 1, "x-emisor": emisor},
            ),
            routing_key=espera,
            mandatory=True,
        )
        await m.ack()  # la copia ya está (confirmada) en la cola de espera
        logger.warning("Encargo %s: la subida falló; reintento %s dentro de %s", m.message_id, hecho + 1, espera)
        return "reintento"

    async def _a_la_dlq(self, m: AbstractIncomingMessage, motivo: str) -> str:
        logger.error("Encargo %s a la DLQ: %s", m.message_id, motivo)
        await m.reject(requeue=False)
        return "dlq"


def registrar_metrica(consumidor: ConsumidorDeEncargos) -> None:
    """gastos.mensajeria.mensajes{cola}: lo que espera en su DLQ, por su conexión autenticada (rabbitmq_prometheus no
    está activado: va sin autenticación). El mismo nombre que en Django: una sola alerta (más de 0)."""
    medidor.create_observable_gauge(
        "gastos.mensajeria.mensajes",
        callbacks=[consumidor.observar],
        unit="{mensaje}",
        description="Mensajes en una cola de RabbitMQ (las DLQ)",
    )
