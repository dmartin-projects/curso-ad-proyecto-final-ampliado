"""Lo que el broker no deja hacer (módulo 122), contra RabbitMQ de verdad: cada usuario solo lo suyo, nadie en claro,
nadie con otra CA y nadie firmando como otro (user_id). Los mismos usuarios, contraseñas y permisos que en desarrollo
(infra/rabbitmq/definitions.json), en un vhost de usar y tirar con la topología de /servicios."""

import json
import socket
import ssl
import urllib.error
import urllib.request

import amqp
import pytest
from django.core.exceptions import ImproperlyConfigured
from kombu import Connection

from core.infrastructure.rabbitmq.conexion import conexion, opciones_tls
from eventos.tests.infrastructure.rabbitmq.broker import conectar, esperar, exigir_broker, no_disponible, rmq


def publicar(usuario, vhost, exchange, *, routing_key="", user_id=None):
    c = conectar(usuario, vhost)
    try:
        canal = c.channel()
        canal.confirm_select()
        canal.basic_publish_confirm(
            amqp.Message(b"{}", user_id=user_id or usuario), exchange=exchange, routing_key=routing_key, mandatory=True
        )
    finally:
        c.release()


def test_sin_credenciales_no_hay_conexion():
    with pytest.raises(ImproperlyConfigured, match="RABBITMQ_COMANDOS_USUARIO"):
        conexion("gastos-comandos", "", variables="RABBITMQ_COMANDOS_USUARIO y RABBITMQ_COMANDOS_CONTRASENA")


def test_con_una_contrasena_mala_no_entra(vhost):
    with pytest.raises(amqp.exceptions.AccessRefused, match="ACCESS_REFUSED"):
        conectar("gastos-comandos", vhost, contrasena="la-que-no-es")


def test_guest_no_existe(vhost):
    with pytest.raises(amqp.exceptions.AccessRefused):
        conectar("gastos-comandos", vhost, contrasena="guest").release()
    c = Connection(f"amqps://guest:guest@{rmq.HOST}:{rmq.PUERTO}//", ssl=opciones_tls(rmq.CA, rmq.HOST))
    with pytest.raises(amqp.exceptions.AccessRefused):
        c.connect()


def test_en_claro_no_hay_puerto():
    exigir_broker()  # sin broker, el 5672 cerrado no demostraría nada
    with pytest.raises(OSError):
        socket.create_connection((rmq.HOST, 5672), timeout=2).close()


def test_con_otra_ca_no_hay_handshake(vhost, tmp_path):
    from core.tests import pki

    ca = pki.script()
    otra = ca.crear_ca("Otra CA")
    (tmp_path / "otra.crt").write_bytes(ca.pem_certificado(otra.certificado))
    c = Connection(
        f"amqps://gastos-comandos:x@{rmq.HOST}:{rmq.PUERTO}/", ssl=opciones_tls(tmp_path / "otra.crt", rmq.HOST)
    )
    with pytest.raises(ssl.SSLCertVerificationError, match="certificate verify failed"):
        c.connect()


def test_el_relay_publica_encargos_y_nada_mas(vhost):
    publicar("gastos-comandos", vhost, "maquetador.encargos", routing_key="maquetador.encargos")
    with pytest.raises(amqp.exceptions.AccessRefused, match="write access to exchange 'gastos.informes.respuestas'"):
        publicar("gastos-comandos", vhost, "gastos.informes.respuestas", routing_key="gastos.informes.respuestas")
    with pytest.raises(amqp.exceptions.AccessRefused, match="read access to queue 'maquetador.encargos'"):
        esperar("maquetador.encargos", vhost, usuario="gastos-comandos", segundos=0.1)


def test_quien_escucha_las_respuestas_no_puede_encargar(vhost):
    with pytest.raises(amqp.exceptions.AccessRefused, match="write access to exchange 'maquetador.encargos'"):
        publicar("gastos-respuestas", vhost, "maquetador.encargos", routing_key="maquetador.encargos")
    with pytest.raises(amqp.exceptions.AccessRefused, match="read access to queue 'maquetador.encargos'"):
        esperar("maquetador.encargos", vhost, usuario="gastos-respuestas", segundos=0.1)


def test_el_maquetador_no_puede_escribir_en_la_cola_de_django_que_no_es_la_suya(vhost):
    """Puede contestar (gastos.informes.respuestas), pero no encargar ni tocar el vhost de Celery."""
    with pytest.raises(amqp.exceptions.AccessRefused, match="write access to exchange 'maquetador.encargos'"):
        publicar("maquetador", vhost, "maquetador.encargos", routing_key="maquetador.encargos")
    with pytest.raises(amqp.exceptions.NotAllowed, match="access to vhost '/' refused for user 'maquetador'"):
        conectar("maquetador", "/")


def test_nadie_firma_como_otro(vhost):
    """El user_id lo comprueba RabbitMQ: el relay no puede mandar un encargo «del maquetador» (ni al revés)."""
    with pytest.raises(amqp.exceptions.PreconditionFailed, match="user_id property set to 'maquetador'"):
        publicar(
            "gastos-comandos", vhost, "maquetador.encargos", routing_key="maquetador.encargos", user_id="maquetador"
        )
    with pytest.raises(amqp.exceptions.PreconditionFailed, match="but authenticated user was 'maquetador'"):
        publicar(
            "maquetador",
            vhost,
            "gastos.informes.respuestas",
            routing_key="gastos.informes.respuestas",
            user_id="gastos-comandos",
        )


def test_celery_no_lee_los_comandos(vhost):
    with pytest.raises(amqp.exceptions.NotAllowed, match="refused for user 'gastos-celery'"):
        conectar("gastos-celery", vhost)


def test_celery_en_su_vhost_con_tls(settings):
    """El broker de Celery de verdad: CELERY_BROKER_URL y CELERY_BROKER_USE_SSL de base.py, con su usuario."""
    exigir_broker()
    from config.settings.base import broker_de_celery

    c = Connection(
        broker_de_celery("gastos-celery", rmq.contrasenas()["gastos-celery"]), ssl=opciones_tls(rmq.CA, rmq.HOST)
    )
    c.connect()
    try:
        assert c.connected and c.virtual_host == "/"
        with pytest.raises(amqp.exceptions.AccessRefused, match="configure access to queue 'gastos.informes"):
            c.channel().queue_declare("gastos.informes.respuestas", durable=True)  # en "/" solo lo de Celery
    finally:
        c.release()


def test_nadie_declara_ni_borra_la_topologia(vhost):
    for usuario in ("gastos-comandos", "gastos-respuestas", "maquetador"):
        c = conectar(usuario, vhost)
        try:
            with pytest.raises(amqp.exceptions.AccessRefused, match="configure access"):
                c.channel().queue_delete("maquetador.encargos")
        finally:
            c.release()


def test_el_monitor_del_panel_ve_pero_no_lee_ni_publica(vhost):
    with pytest.raises(amqp.exceptions.AccessRefused, match="read access"):
        esperar("maquetador.encargos", vhost, usuario="monitor", segundos=0.1)
    contrasena = rmq.contrasenas()["monitor"]
    contexto = ssl.create_default_context(cafile=str(rmq.CA))

    def pedir(ruta, cuerpo=None):
        peticion = urllib.request.Request(
            f"https://{rmq.HOST}:{rmq.PANEL_PUERTO}/api/{ruta}", data=cuerpo, method="POST" if cuerpo else "GET"
        )
        peticion.add_header(
            "Authorization", "Basic " + __import__("base64").b64encode(f"monitor:{contrasena}".encode()).decode()
        )
        peticion.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(peticion, context=contexto, timeout=5) as r:
            return json.load(r)

    try:
        colas = {q["name"] for q in pedir(f"queues/{urllib.request.quote(vhost, safe='')}")}
    except urllib.error.URLError as e:
        no_disponible(f"sin el panel de desarrollo en :{rmq.PANEL_PUERTO} ({e})")
    assert "maquetador.encargos" in colas  # lo ve…
    cuerpo = json.dumps({"count": 1, "ackmode": "ack_requeue_true", "encoding": "auto"}).encode()
    with pytest.raises(urllib.error.HTTPError) as e:  # …pero no lee mensajes
        pedir(f"queues/{urllib.request.quote(vhost, safe='')}/maquetador.encargos/get", cuerpo)
    assert e.value.code == 401


def test_los_dias_que_le_quedan_al_certificado_que_sirve_rabbitmq(settings):
    """La métrica de Beat (gastos.tls.dias_restantes{certificado="rabbitmq"}): el certificado que SIRVE el broker."""
    exigir_broker()
    from core.infrastructure.telemetry.caducidad_tls import dias_del_broker

    dias, atributos = dias_del_broker(f"{rmq.HOST}:{rmq.PUERTO}", rmq.CA)
    assert atributos == {"certificado": "rabbitmq", "tipo": "servicio"} and 0 < dias <= 90
