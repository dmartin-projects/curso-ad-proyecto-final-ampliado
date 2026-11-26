"""Ejercicio 2 del 121: rotar la contraseña SCRAM de un servicio sin cortes, con dos usuarios que se turnan.

Contra el broker de desarrollo, con un usuario de usar y tirar (y su pareja -b) con los permisos del relay. Lo que se
ve: cambiar la contraseña de un usuario no corta las conexiones abiertas, pero sí las nuevas (un reinicio en ese
momento, un corte); con la pareja, el servicio cambia de usuario cuando quiere y nada se corta; y borrar el usuario
viejo quita también sus ACLs, que se comprueban en cada petición: solo cuando ningún proceso lo usa.
"""

import secrets
import uuid

from confluent_kafka import KafkaError, Producer

from eventos.tests.infrastructure.kafka import broker

SILENCIO = {"log_level": 0, "delivery.timeout.ms": 10_000}


def _entregar(p: Producer, topic: str) -> KafkaError | None:
    resultado = []
    p.produce(topic, value=b"x", on_delivery=lambda e, _m: resultado.append(e))
    p.flush(15)
    return resultado[0] if resultado else KafkaError(KafkaError._MSG_TIMED_OUT)


def _config(kafka, usuario, contrasena) -> dict:
    return {**kafka["base"], **SILENCIO, "sasl.username": usuario, "sasl.password": contrasena}


def _conecta(kafka, usuario, contrasena) -> bool:
    return broker.script().puede_conectar(kafka["base"], usuario, contrasena, timeout=4)


def _plan(kafka, nombres, claves: dict[str, str]):
    a = broker.script()
    plan = a.planificar(kafka["admin"], kafka["base"], claves, nombres=nombres, roles=dict.fromkeys(claves, "relay"))
    a.ejecutar(kafka["admin"], plan)
    for usuario, contrasena in plan.usuarios_nuevos.items():
        a.esperar_credencial(kafka["base"], usuario, contrasena)
    return plan


def test_cambiar_la_contrasena_no_corta_lo_abierto_pero_si_lo_nuevo(kafka, nombres):
    usuario, vieja, nueva = f"test-relay-{uuid.uuid4().hex[:8]}", secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    _plan(kafka, nombres, {usuario: vieja})
    try:
        abierto = Producer(_config(kafka, usuario, vieja))
        assert _entregar(abierto, nombres.movimientos) is None
        _plan(kafka, nombres, {usuario: nueva})  # la misma persona, otra contraseña
        assert _entregar(abierto, nombres.movimientos) is None  # la conexión ya autenticada sigue
        assert not _conecta(kafka, usuario, vieja)  # un proceso que (re)arranca con la vieja: corte
        assert _conecta(kafka, usuario, nueva)
    finally:
        broker.borrar_usuario(kafka["admin"], usuario)


def test_rotar_con_la_pareja_sin_cortes(kafka, nombres):
    a = broker.script()
    viejo = f"test-relay-{uuid.uuid4().hex[:8]}"
    nuevo = a.pareja(viejo)
    assert (nuevo, a.pareja(nuevo)) == (f"{viejo}-b", viejo)
    c_vieja, c_nueva = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    _plan(kafka, nombres, {viejo: c_vieja})
    try:
        relay_viejo = Producer(_config(kafka, viejo, c_vieja))
        assert _entregar(relay_viejo, nombres.movimientos) is None

        # Paso 1: las dos (RELAY__KAFKA_CONTRASENA_ANTERIOR). Nace la pareja con los MISMOS permisos
        plan = _plan(kafka, nombres, {viejo: c_vieja, nuevo: c_nueva})
        assert list(plan.usuarios_nuevos) == [nuevo] and not plan.usuarios_sobrantes
        assert {x.principal for x in plan.acls_nuevas} == {f"User:{nuevo}"}
        # El despliegue recrea el relay con el usuario nuevo; mientras, el viejo sigue escribiendo
        relay_nuevo = Producer(_config(kafka, nuevo, c_nueva))
        assert _entregar(relay_nuevo, nombres.movimientos) is None
        assert _entregar(relay_viejo, nombres.movimientos) is None
        assert _conecta(kafka, viejo, c_vieja)  # un reinicio a destiempo con la configuración vieja, también entra

        # Paso 2: ya nadie usa el viejo (fuera la ANTERIOR). Se borran él y sus ACLs
        plan = _plan(kafka, nombres, {nuevo: c_nueva})
        assert plan.usuarios_sobrantes == [viejo]
        assert {x.principal for x in plan.acls_sobrantes} == {f"User:{viejo}"}
        assert _entregar(relay_nuevo, nombres.movimientos) is None
        assert not _conecta(kafka, viejo, c_vieja)
        # Por eso el paso 2 va DESPUÉS: una conexión vieja que siguiera abierta ya no puede escribir (las ACLs se
        # comprueban en cada petición, no al autenticar)
        error = _entregar(relay_viejo, nombres.movimientos)
        assert error is not None and error.code() == KafkaError.TOPIC_AUTHORIZATION_FAILED
    finally:
        for u in (viejo, nuevo):
            broker.borrar_usuario(kafka["admin"], u)


def test_la_pareja_tiene_los_permisos_de_su_servicio():
    a = broker.script()
    assert a.permisos("gastos-relay-b") == a.permisos("gastos-relay")
    assert a.permisos("estadisticas-b") == a.permisos("estadisticas")
    assert a.contrasenas({"KAFKA_CONTRASENA_GASTOS_RELAY_B": "n", "KAFKA_CONTRASENA_GASTOS_RELAY": "v"}) == {
        "gastos-relay": "v",
        "gastos-relay-b": "n",
    }
