"""Kafka con identidad (módulo 121): quién entra (SASL_SSL, SCRAM) y qué puede hacer (ACLs), contra el broker de verdad.

Cada test usa usuarios de usar y tirar con los permisos de un rol del catálogo (infra/kafka/aprovisionar.py) sobre
topics de usar y tirar (fixtures en ../conftest.py): lo que se prueba son las ACLs que se despliegan.
"""

import socket
import ssl
import threading
import time
import uuid

import pytest
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from core.tests import pki
from eventos.tests.infrastructure.kafka import broker

SILENCIO = {"log_level": 0}  # librdkafka escribe cada reintento en stderr: aquí interesa el error, no el ruido


# ── Ayudas ──
def errores_al_conectar(config: dict, segundos: float = 6) -> list[KafkaError]:
    """Los errores de conexión (error_cb) de un productor que intenta pedir metadatos."""
    errores: list[KafkaError] = []
    p = Producer({**config, **SILENCIO, "error_cb": errores.append})
    with pytest.raises(KafkaException):
        p.list_topics(timeout=segundos)
    p.poll(0.5)
    return errores


def entregar(config: dict, topic: str, n: int = 1) -> list[KafkaError | None]:
    """Produce n mensajes y devuelve el resultado de cada entrega (None = confirmada por el broker)."""
    resultados: list[KafkaError | None] = []
    p = Producer({**config, **SILENCIO, "delivery.timeout.ms": 10_000})
    for i in range(n):
        p.produce(topic, key=b"k", value=f"m{i}".encode(), on_delivery=lambda e, _m: resultados.append(e))
    p.flush(15)
    return resultados


def leer(config: dict, topic: str, grupo: str, segundos: float = 15) -> tuple[list, list[KafkaError]]:
    """(mensajes, errores) de un consumidor de `grupo` suscrito a `topic` desde el principio."""
    c = Consumer(
        {**config, **SILENCIO, "group.id": grupo, "auto.offset.reset": "earliest", "enable.auto.commit": False}
    )
    c.subscribe([topic])
    mensajes, errores, fin = [], [], time.monotonic() + segundos
    try:
        while time.monotonic() < fin and not mensajes and not errores:
            m = c.poll(0.5)
            if m is None:
                continue
            (errores.append(m.error()) if m.error() else mensajes.append(m))
    finally:
        c.close()
    return mensajes, errores


def codigos(errores) -> set:
    return {e.code() for e in errores if e is not None}


# ── Autenticación: sin la credencial buena no se entra ──
def test_el_usuario_bueno_entra(usuario_kafka):
    config = usuario_kafka("relay")
    assert broker.script().puede_conectar(config, config["sasl.username"], config["sasl.password"])


def test_con_una_contrasena_mala_no_se_entra(usuario_kafka):
    config = usuario_kafka("relay", **{"sasl.password": "no-es-la-buena-no-es-la-buena"})
    errores = errores_al_conectar(config)
    assert KafkaError._AUTHENTICATION in codigos(errores)
    # en cualquiera: el primero puede ser el de ::1 (localhost en IPv6, sin broker) antes de probar 127.0.0.1
    assert any("invalid credentials with SASL mechanism SCRAM-SHA-512" in e.str() for e in errores)


def test_un_usuario_que_no_existe_no_entra(kafka):
    config = {**kafka["base"], "sasl.username": f"nadie-{uuid.uuid4().hex[:6]}", "sasl.password": "x" * 32}
    assert KafkaError._AUTHENTICATION in codigos(errores_al_conectar(config))


def test_sin_credenciales_solo_tls_el_broker_corta(kafka):
    """TLS bueno (nuestra CA) pero sin SASL: el broker espera el handshake de SASL y cierra la conexión."""
    config = {k: v for k, v in kafka["base"].items() if not k.startswith("sasl.")} | {"security.protocol": "SSL"}
    errores = errores_al_conectar(config)
    assert codigos(errores) <= {KafkaError._TRANSPORT, KafkaError._ALL_BROKERS_DOWN}
    assert errores  # nunca llega a pedir metadatos


def test_en_claro_plaintext_no_hay_kafka(kafka):
    """El cliente de antes del 121 (PLAINTEXT): el broker no habla Kafka sin TLS en ningún puerto."""
    errores = errores_al_conectar({"bootstrap.servers": kafka["base"]["bootstrap.servers"]})
    assert codigos(errores) <= {KafkaError._TRANSPORT, KafkaError._ALL_BROKERS_DOWN}
    assert errores


def test_con_otra_ca_el_cliente_no_se_fia_del_broker(kafka, tmp_path):
    """El cliente solo confía en NUESTRA CA: con otra, el handshake falla antes de mandar la contraseña."""
    ca = pki.script()
    ajena = tmp_path / "ajena.crt"
    ajena.write_bytes(ca.pem_certificado(ca.crear_ca("Otra CA").certificado))
    errores = errores_al_conectar({**kafka["base"], "ssl.ca.location": str(ajena)})
    assert KafkaError._SSL in codigos(errores)
    assert "certificate verify failed" in " ".join(e.str() for e in errores)


@pytest.fixture
def servidor_tls(tmp_path):
    """servidor_tls(dns) → (puerto, ca, handshakes): un servidor TLS con un certificado de una CA de usar y tirar para
    esos nombres. Cuenta los handshakes completos (después no habla Kafka: basta para ver si el cliente se fía)."""
    ca = pki.script()
    autoridad = ca.crear_ca("CA de la prueba")
    (tmp_path / "ca.crt").write_bytes(ca.pem_certificado(autoridad.certificado))
    hilos, conexiones = [], []

    def crear(dns: tuple[str, ...]):
        e = ca.emitir(autoridad, ca.Perfil("kafka", "kafka", dns, frozenset({ca.SERVIDOR})))
        (tmp_path / "s.crt").write_bytes(ca.pem_certificado(e.certificado))
        (tmp_path / "s.key").write_bytes(ca.pem_clave(e.clave))
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(tmp_path / "s.crt", tmp_path / "s.key")
        escucha = socket.create_server(("127.0.0.1", 0))
        escucha.settimeout(8)
        conexiones.append(escucha)
        handshakes = []

        def atender():
            try:
                while True:
                    s, _ = escucha.accept()
                    try:
                        with contexto.wrap_socket(s, server_side=True):
                            handshakes.append(1)
                    except (ssl.SSLError, OSError):
                        pass
            except OSError:
                return

        hilo = threading.Thread(target=atender, daemon=True)
        hilo.start()
        hilos.append(hilo)
        return escucha.getsockname()[1], tmp_path / "ca.crt", handshakes

    yield crear
    for c in conexiones:
        c.close()


@pytest.mark.parametrize(("dns", "se_fia"), [(("otro-servidor",), False), (("localhost",), True)])
def test_el_cliente_comprueba_el_nombre_del_certificado(servidor_tls, settings, dns, se_fia):
    """La configuración del relay con un "broker" de NUESTRA CA (aquí, la de la prueba) pero con otro nombre: con
    ssl.endpoint.identification.algorithm=https, el handshake no termina. Sin broker de verdad: solo el TLS."""
    from eventos.infrastructure.messaging.kafka import config_base

    puerto, ca, handshakes = servidor_tls(dns)
    settings.KAFKA_BOOTSTRAP_SERVERS, settings.KAFKA_CA = f"localhost:{puerto}", str(ca)
    errores: list[KafkaError] = []
    p = Producer({**config_base("u", "p"), **SILENCIO, "error_cb": errores.append})
    with pytest.raises(KafkaException):
        p.list_topics(timeout=3)
    p.poll(0.5)
    assert bool(handshakes) is se_fia
    if not se_fia:
        assert KafkaError._SSL in codigos(errores)
        # el nombre no casa: lo mismo que una CA ajena (en cualquiera de los errores: el primero puede ser el de ::1)
        assert any("certificate verify failed" in e.str() for e in errores)


# ── Autorización: cada usuario, lo suyo ──
def test_el_relay_escribe_en_sus_topics(usuario_kafka, nombres):
    relay = usuario_kafka("relay")
    for topic in nombres.eventos:
        assert entregar(relay, topic) == [None]


def test_el_relay_es_idempotente_sin_permisos_de_cluster(usuario_kafka, nombres, kafka):
    """enable.idempotence pide un producer id (InitProducerId): desde Kafka 3.0 (KIP-679) basta WRITE en un topic,
    sin IdempotentWrite sobre el clúster. El catálogo no lo da, y el relay idempotente funciona."""
    acls = broker.script().enlaces("x", broker.script().permisos("gastos-relay"))
    assert {a.restype.name for a in acls} == {"TOPIC"}
    relay = usuario_kafka("relay", **{"enable.idempotence": True, "acks": "all"})
    assert entregar(relay, nombres.movimientos, n=5) == [None] * 5


def test_el_relay_no_puede_leer(usuario_kafka, nombres):
    relay = usuario_kafka("relay")
    assert entregar(relay, nombres.movimientos) == [None]
    mensajes, errores = leer(relay, nombres.movimientos, nombres.grupo)
    assert not mensajes
    assert codigos(errores) & {KafkaError.GROUP_AUTHORIZATION_FAILED, KafkaError.TOPIC_AUTHORIZATION_FAILED}


def test_el_relay_no_escribe_en_la_dlq_de_estadisticas(usuario_kafka, nombres):
    assert codigos(entregar(usuario_kafka("relay"), nombres.aparcados)) == {KafkaError.TOPIC_AUTHORIZATION_FAILED}


def test_el_relay_no_crea_topics(usuario_kafka):
    relay = AdminClient({**usuario_kafka("relay"), **SILENCIO})
    nombre = f"test.intruso.{uuid.uuid4().hex[:8]}"
    with pytest.raises(KafkaException) as e:
        relay.create_topics([NewTopic(nombre, 1, 1)], request_timeout=10)[nombre].result()
    assert e.value.args[0].code() in (KafkaError.TOPIC_AUTHORIZATION_FAILED, KafkaError.CLUSTER_AUTHORIZATION_FAILED)


def test_estadisticas_lee_los_eventos_con_su_grupo(usuario_kafka, nombres, kafka):
    assert entregar(kafka["base"], nombres.movimientos) == [None]
    mensajes, errores = leer(usuario_kafka("estadisticas"), nombres.movimientos, nombres.grupo)
    assert [m.value() for m in mensajes] == [b"m0"] and not errores


def test_estadisticas_no_puede_escribir_en_gastos_movimientos(usuario_kafka, nombres):
    """Solo el relay publica eventos: un estadisticas comprometido no puede inventarse movimientos."""
    assert codigos(entregar(usuario_kafka("estadisticas"), nombres.movimientos)) == {
        KafkaError.TOPIC_AUTHORIZATION_FAILED
    }


def test_estadisticas_escribe_y_lee_su_dlq(usuario_kafka, nombres):
    estadisticas = usuario_kafka("estadisticas")
    assert entregar(estadisticas, nombres.aparcados) == [None]
    mensajes, _ = leer(estadisticas, nombres.aparcados, nombres.grupo_reintentos)
    assert len(mensajes) == 1


def test_estadisticas_con_otro_grupo_no(usuario_kafka, nombres, kafka):
    assert entregar(kafka["base"], nombres.movimientos) == [None]
    mensajes, errores = leer(usuario_kafka("estadisticas"), nombres.movimientos, "un-grupo-que-no-es-el-suyo")
    assert not mensajes and KafkaError.GROUP_AUTHORIZATION_FAILED in codigos(errores)


def test_estadisticas_no_borra_topics(usuario_kafka, nombres):
    estadisticas = AdminClient({**usuario_kafka("estadisticas"), **SILENCIO})
    with pytest.raises(KafkaException) as e:
        estadisticas.delete_topics([nombres.movimientos], request_timeout=10)[nombres.movimientos].result()
    assert e.value.args[0].code() == KafkaError.TOPIC_AUTHORIZATION_FAILED


def test_kafka_ui_lee_pero_no_escribe(usuario_kafka, nombres, kafka):
    assert entregar(kafka["base"], nombres.movimientos) == [None]
    ui = usuario_kafka("kafka-ui")
    assert codigos(entregar(ui, nombres.movimientos)) == {KafkaError.TOPIC_AUTHORIZATION_FAILED}
    # Lee sin grupo (assign), como el panel: los mensajes de un topic, desde el principio
    from confluent_kafka import TopicPartition

    c = Consumer({**ui, **SILENCIO, "group.id": "kafka-ui-no-confirma", "enable.auto.commit": False})
    particiones = c.list_topics(nombres.movimientos, timeout=10).topics[nombres.movimientos].partitions
    c.assign([TopicPartition(nombres.movimientos, p, 0) for p in particiones])
    mensaje, fin = None, time.monotonic() + 15
    while mensaje is None and time.monotonic() < fin:
        m = c.poll(0.5)
        mensaje = m if m is not None and not m.error() else None
    c.close()
    assert mensaje is not None and mensaje.value() == b"m0"


def test_kafka_ui_no_borra_ni_crea(usuario_kafka, nombres):
    ui = AdminClient({**usuario_kafka("kafka-ui"), **SILENCIO})
    with pytest.raises(KafkaException):
        ui.delete_topics([nombres.movimientos], request_timeout=10)[nombres.movimientos].result()
    nombre = f"test.intruso.{uuid.uuid4().hex[:8]}"
    with pytest.raises(KafkaException):
        ui.create_topics([NewTopic(nombre, 1, 1)], request_timeout=10)[nombre].result()


# ── El aprovisionamiento: idempotente y declarativo ──
def test_aplicar_dos_veces_no_cambia_nada(kafka, nombres):
    a, admin, base = broker.script(), kafka["admin"], kafka["base"]
    usuario, contrasena = broker.usuario_temporal(admin, "estadisticas", nombres)
    try:
        segundo = a.planificar(admin, base, {usuario: contrasena}, nombres=nombres, roles={usuario: "estadisticas"})
        assert segundo.vacio()
        assert a.resumen(segundo) == [f"usuario {usuario}: contraseña al día"]
    finally:
        broker.borrar_usuario(admin, usuario)


def test_una_acl_puesta_a_mano_desaparece(kafka, nombres, usuario_kafka):
    """Alguien da WRITE en gastos.movimientos a estadisticas a mano: el siguiente aplicar la quita."""
    a, admin = broker.script(), kafka["admin"]
    estadisticas = usuario_kafka("estadisticas")
    usuario = estadisticas["sasl.username"]
    de_mas = a.enlaces(usuario, [a.Permiso("topic", nombres.movimientos, ("WRITE",))])
    for f in admin.create_acls(list(de_mas)).values():
        f.result()
    plan = a.planificar(admin, kafka["base"], {}, nombres=nombres, roles={usuario: "estadisticas"})
    assert plan.acls_sobrantes == de_mas and not plan.acls_nuevas
    a.ejecutar(admin, plan)
    assert a.planificar(admin, kafka["base"], {}, nombres=nombres, roles={usuario: "estadisticas"}).vacio()


def test_una_contrasena_cambiada_se_vuelve_a_poner(kafka, nombres, usuario_kafka):
    a, admin = broker.script(), kafka["admin"]
    relay = usuario_kafka("relay")
    usuario, buena = relay["sasl.username"], relay["sasl.password"]
    plan = a.planificar(admin, kafka["base"], {usuario: "otra-" + buena}, nombres=nombres, roles={usuario: "relay"})
    assert list(plan.usuarios_nuevos) == [usuario]
    assert all("otra-" not in linea and buena not in linea for linea in a.resumen(plan))  # sin contraseñas


def test_podar_borra_usuarios_y_acls_que_no_son_del_catalogo(kafka, nombres):
    a, admin, base = broker.script(), kafka["admin"], kafka["base"]
    huerfano, _ = broker.usuario_temporal(admin, "relay", nombres)
    try:
        plan = a.planificar(admin, base, {}, podar=True)
        assert huerfano in plan.usuarios_sobrantes
        assert {x.principal for x in plan.acls_sobrantes} >= {f"User:{huerfano}"}
        assert "admin" not in plan.usuarios_sobrantes and "kafka" not in plan.usuarios_sobrantes
    finally:
        broker.borrar_usuario(admin, huerfano)


# ── La caducidad de su certificado (la alerta certificado-caduca del 120) ──
def test_los_dias_que_le_quedan_al_certificado_que_sirve_el_broker(kafka, settings):
    from pathlib import Path

    from core.infrastructure.telemetry.caducidad_tls import dias_del_broker

    dias, atributos = dias_del_broker(settings.KAFKA_BOOTSTRAP_SERVERS, Path(settings.KAFKA_CA))
    assert atributos == {"certificado": "kafka", "tipo": "servicio"} and 0 < dias <= 90


def test_un_broker_con_un_certificado_de_otra_ca_no_da_dato(servidor_tls, tmp_path):
    from core.infrastructure.telemetry.caducidad_tls import dias_del_broker

    puerto, _ca_de_la_prueba, _ = servidor_tls(("localhost",))
    ca = pki.script()
    otra = tmp_path / "otra.crt"
    otra.write_bytes(ca.pem_certificado(ca.crear_ca("Otra").certificado))
    with pytest.raises(ssl.SSLCertVerificationError):
        dias_del_broker(f"localhost:{puerto}", otra)
