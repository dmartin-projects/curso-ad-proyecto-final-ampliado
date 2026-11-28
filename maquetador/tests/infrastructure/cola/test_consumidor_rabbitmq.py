"""El consumidor de encargos contra RabbitMQ de verdad (módulo 122): el camino bueno, los mensajes que van a la DLQ,
los reintentos con TTL y lo que el broker no deja hacer al usuario del maquetador."""

import asyncio
import hashlib
import json
import ssl
import time
from datetime import UTC, datetime, timedelta

import aio_pika
import aiormq
import pytest

from maquetador.infrastructure.cola import mensajes
from tests.infrastructure.cola.conftest import (
    PDF,
    ajustes,
    conectar,
    consumidor,
    contar,
    encargo,
    esperar_mensaje,
    exigir_broker,
    mensaje,
    publicar_encargo,
    rmq,
)


async def atender(vhost, almacen, m: aio_pika.Message, **cambios):
    """Publica el encargo como gastos-comandos y deja que el consumidor de verdad lo procese."""
    c = consumidor(ajustes(vhost, almacen, **cambios))
    await c.conectar()
    resultados = []
    original = c.procesar

    async def contando(entrante):
        resultados.append(await original(entrante))

    c.procesar = contando
    parar = asyncio.Event()
    tarea = asyncio.create_task(c.escuchar(parar))
    await publicar_encargo(vhost, m)
    for _ in range(100):
        if resultados:
            break
        await asyncio.sleep(0.1)
    return c, parar, tarea, resultados


async def terminar(c, parar, tarea):
    parar.set()
    await tarea
    await c.cerrar()


async def test_un_encargo_se_maqueta_se_sube_y_se_contesta(vhost, almacen):
    trabajo, cuerpo = encargo(almacen)
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo))
    respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas")
    await terminar(c, parar, tarea)

    assert resultados == ["maquetado"]
    [(subido, tipo)] = almacen.objetos.values()
    assert subido == PDF and tipo == "application/pdf"  # el PDF no viaja por la cola: va al almacenamiento
    assert respuesta.type == mensajes.MAQUETADO and respuesta.correlation_id == trabajo
    assert respuesta.user_id == "maquetador"  # lo comprobó RabbitMQ al publicarla
    datos = json.loads(respuesta.body)
    assert datos["clave"].endswith(".pdf") and int(datos["tamano"]) == len(PDF)
    assert datos["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert await contar(vhost, "maquetador.encargos") == 0  # con ack
    assert await contar(vhost, "maquetador.encargos.dlq") == 0


async def test_datos_que_no_valen_se_contestan_y_el_encargo_va_a_la_dlq(vhost, almacen):
    trabajo, cuerpo = encargo(almacen, color="url(http://169.254.169.254)")  # el veneno: CSS en un style
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo))
    respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas")
    await asyncio.sleep(0.3)
    en_dlq = await contar(vhost, "maquetador.encargos.dlq")
    await terminar(c, parar, tarea)

    assert resultados == ["dlq"] and en_dlq == 1 and almacen.peticiones == 0
    assert respuesta.type == mensajes.FALLIDA
    assert json.loads(respuesta.body).get("reintentable", False) is False


async def test_una_url_de_subida_que_no_es_del_almacenamiento_ni_se_pide(vhost, almacen):
    trabajo, cuerpo = encargo(almacen, url="http://169.254.169.254/latest/meta-data/")
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo))
    respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas")
    await terminar(c, parar, tarea)

    assert resultados == ["dlq"] and almacen.peticiones == 0
    assert "no es de un almacenamiento permitido" in json.loads(respuesta.body)["motivo"]


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"type": "celery.task"}, "otro tipo"),
        ({"headers": {"x-version-esquema": "9"}}, "una versión que no conoce"),
        ({"reply_to": "maquetador.encargos"}, "un reply_to que no es de respuestas"),
        ({"correlation_id": "otro"}, "un trabajo que no es el del correlation_id"),
    ],
)
async def test_lo_que_no_se_entiende_va_a_la_dlq_sin_contestar(vhost, almacen, cambios, motivo):
    trabajo, cuerpo = encargo(almacen)
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo, **cambios))
    await asyncio.sleep(0.3)
    en_dlq = await contar(vhost, "maquetador.encargos.dlq")
    sin_respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas", segundos=1)
    await terminar(c, parar, tarea)
    assert resultados == ["dlq"] and en_dlq == 1 and sin_respuesta is None, motivo


async def test_un_encargo_caducado_no_se_maqueta(vhost, almacen):
    trabajo, cuerpo = encargo(almacen)
    m = mensaje(cuerpo, trabajo, caduca=datetime.now(UTC) - timedelta(seconds=1))
    c, parar, tarea, resultados = await atender(vhost, almacen, m)
    await terminar(c, parar, tarea)
    assert resultados == ["dlq"] and almacen.peticiones == 0


async def test_una_subida_que_falla_se_reintenta_tras_la_espera_con_ttl(vhost, almacen):
    almacen.fallos = [503]  # la primera subida falla; la del reintento, no
    trabajo, cuerpo = encargo(almacen)
    inicio = time.monotonic()
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo))
    respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas", segundos=15)
    espera = time.monotonic() - inicio
    await terminar(c, parar, tarea)

    assert resultados == ["reintento", "maquetado"]
    assert espera >= 5  # la copia esperó en maquetador.encargos.espera.5s (TTL) y volvió por el dead-letter
    assert respuesta.type == mensajes.MAQUETADO and almacen.peticiones == 2
    assert respuesta.correlation_id == trabajo


async def test_agotados_los_reintentos_contesta_que_se_puede_volver_a_encargar(vhost, almacen):
    almacen.fallos = [503, 503]
    trabajo, cuerpo = encargo(almacen)
    c, parar, tarea, resultados = await atender(vhost, almacen, mensaje(cuerpo, trabajo))
    respuesta = await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="gastos-respuestas", segundos=15)
    await asyncio.sleep(0.3)
    en_dlq = await contar(vhost, "maquetador.encargos.dlq")
    await terminar(c, parar, tarea)

    assert resultados == ["reintento", "dlq"] and en_dlq == 1
    assert respuesta.type == mensajes.FALLIDA and json.loads(respuesta.body)["reintentable"] is True


async def test_un_error_inesperado_devuelve_el_encargo_y_el_delivery_limit_lo_aparta_a_la_dlq(vhost, almacen):
    """Un fallo del código: el encargo vuelve a la cola, y tras cinco devoluciones (delivery-limit 5), a la sexta, la
    política lo manda a la DLQ. Con reject: desde RabbitMQ 4.3, un nack con requeue no cuenta para el límite."""
    trabajo, cuerpo = encargo(almacen)
    c = consumidor(ajustes(vhost, almacen))
    await c.conectar()
    resultados = []
    original = c.procesar

    async def roto(entrante):
        raise RuntimeError("un fallo del código")

    async def contando(entrante):
        resultados.append(await original(entrante))

    c._procesar, c.procesar = roto, contando
    parar = asyncio.Event()
    tarea = asyncio.create_task(c.escuchar(parar))
    await publicar_encargo(vhost, mensaje(cuerpo, trabajo))
    for _ in range(100):
        if await contar(vhost, "maquetador.encargos.dlq"):
            break
        await asyncio.sleep(0.1)
    en_dlq = await contar(vhost, "maquetador.encargos.dlq")
    await terminar(c, parar, tarea)

    assert en_dlq == 1 and resultados == ["devuelto"] * 6
    assert almacen.peticiones == 0


# ── Lo que el broker no deja hacer (ataques) ──
async def test_el_maquetador_no_puede_encargarse_trabajos(vhost):
    with pytest.raises(aiormq.exceptions.ChannelAccessRefused, match="write access to exchange 'maquetador.encargos'"):
        await publicar_encargo(vhost, aio_pika.Message(b"{}", user_id="maquetador"), usuario="maquetador")


async def test_el_maquetador_no_puede_leer_las_respuestas_de_django(vhost):
    with pytest.raises(aiormq.exceptions.ChannelAccessRefused, match="read access to queue"):
        await esperar_mensaje(vhost, "gastos.informes.respuestas", usuario="maquetador", segundos=0.1)


async def test_nadie_puede_hacerse_pasar_por_otro_en_el_user_id(vhost):
    """El maquetador puede escribir en las respuestas, pero no firmar como gastos-comandos: RabbitMQ cierra el canal."""
    async with await conectar("maquetador", vhost) as c:
        canal = await c.channel()
        x = await canal.get_exchange("gastos.informes.respuestas", ensure=False)
        with pytest.raises(
            aiormq.exceptions.ChannelPreconditionFailed, match="user_id property set to 'gastos-comandos'"
        ):
            await x.publish(
                aio_pika.Message(b"{}", user_id="gastos-comandos"), routing_key="gastos.informes.respuestas"
            )


async def test_el_maquetador_no_puede_crear_ni_borrar_colas(vhost):
    async with await conectar("maquetador", vhost) as c:
        canal = await c.channel()
        with pytest.raises(aiormq.exceptions.ChannelAccessRefused, match="configure access"):
            await canal.declare_queue("maquetador.mia", durable=True)


async def test_sin_la_contrasena_buena_no_entra(vhost):
    with pytest.raises(aiormq.exceptions.ProbableAuthenticationError):
        await conectar("maquetador", vhost, contrasena="la-que-no-es")


async def test_no_entra_en_el_vhost_de_celery():
    exigir_broker()
    # 530 NOT_ALLOWED al abrir la conexión (aiormq lo cuenta como un Connection.Close inesperado)
    with pytest.raises((aiormq.exceptions.ConnectionNotAllowed, aiormq.exceptions.InvalidFrameError)):
        await conectar("maquetador", "/")


async def test_con_otra_ca_no_hay_handshake(vhost, tmp_path):
    from tests.infrastructure.conftest import ca

    otra = ca.crear_ca("Otra CA")
    (tmp_path / "otra.crt").write_bytes(ca.pem_certificado(otra.certificado))
    with pytest.raises((ssl.SSLCertVerificationError, aiormq.exceptions.AMQPConnectionError)):
        await conectar("maquetador", vhost, ssl_context=ssl.create_default_context(cafile=str(tmp_path / "otra.crt")))


async def test_el_5672_en_claro_no_existe(vhost):
    with pytest.raises((ConnectionError, OSError, aiormq.exceptions.AMQPConnectionError)):
        await aio_pika.connect(host=rmq.HOST, port=5672, login="maquetador", password="x", virtualhost=vhost, timeout=3)
