# /// script
# requires-python = ">=3.13"
# dependencies = ["confluent-kafka==2.16.0"]
# ///
"""infra/kafka/aprovisionar.py — los usuarios SCRAM y las ACLs de Kafka, como código (módulo 121)

    uv run infra/kafka/aprovisionar.py desarrollo                  # contraseñas de desarrollo (las que falten) y los
                                                                   # .env de cada pieza → infra/local/kafka/
    uv run infra/kafka/aprovisionar.py aplicar --desde infra/local/kafka   # desarrollo y CI, con el broker arrancado
    python aprovisionar.py aplicar                                 # producción: contenedor kafka-admin (compose.prod.yaml)
    uv run infra/kafka/aprovisionar.py comprobar --desde …         # qué cambiaría, sin cambiar nada (exit 1 si algo)

Conecta como `admin` (el único super user además del propio broker) y deja el broker como dice el catálogo de abajo:

- Un usuario SCRAM-SHA-512 por servicio. El broker guarda solo un *salted hash* (con su sal y 8192 iteraciones): ni
  el broker ni sus metadatos tienen la contraseña. La calcula el cliente (librdkafka, en esta máquina) y no viaja en
  ninguna línea de órdenes. Si la que hay ya vale (se prueba a conectar con ella), no se toca.
- Las ACLs de cada usuario, EXACTAS: las que faltan se crean y las que sobran se borran. Una ACL puesta a mano a un
  usuario del catálogo desaparece en el siguiente despliegue. Con --podar, también los usuarios y las ACLs de
  principales que no son del catálogo (los de los tests que se quedaron a medias, el usuario viejo de una rotación).

En cada entorno solo existen los usuarios cuya contraseña se da: en producción no hay kafka-ui.

Por qué este script y no `kafka-configs.sh` + `kafka-acls.sh`: lee el estado y aplica la DIFERENCIA (idempotente, y lo
que sobra se va), lo pueden importar los tests (las mismas ACLs sobre topics de usar y tirar), las contraseñas no
pasan por argv (`--add-config 'SCRAM-SHA-512=[password=…]'` se ve en `ps`) y cada orden no arranca una JVM. Es la
misma biblioteca que usan el relay y estadísticas (confluent-kafka 2.16, con librdkafka).

Los nombres de los topics son los de `manage.py crear_topics` (backend/eventos/infrastructure/messaging/kafka.py) y los
de los grupos, los de estadísticas (estadisticas/ajustes.py): un test de Django comprueba que coinciden.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from confluent_kafka import KafkaException
from confluent_kafka.admin import (
    AclBinding,
    AclBindingFilter,
    AclOperation,
    AclPermissionType,
    AdminClient,
    ResourcePatternType,
    ResourceType,
    ScramCredentialInfo,
    ScramMechanism,
    UserScramCredentialDeletion,
    UserScramCredentialUpsertion,
)

RAIZ = Path(__file__).resolve().parents[2]
DESARROLLO = RAIZ / "infra" / "local" / "kafka"  # en .gitignore
CA_DESARROLLO = RAIZ / "infra" / "local" / "ca" / "ca" / "ca.crt"  # la CA de desarrollo del 120 (infra/ca/crear.py)
ADMIN = "admin"  # super.users (infra/kafka/broker.env): lo crea el broker al formatear (infra/kafka/arrancar.sh)
BROKER = "kafka"  # el propio broker (mTLS en BROKER y CONTROLLER): tampoco es del catálogo
ITERACIONES = 8192  # SCRAM: entre 4096 (el mínimo de Kafka) y 16384 (su máximo); las mismas que el admin (arrancar.sh)


# ── El catálogo ──
@dataclass(frozen=True)
class Nombres:
    """Los recursos de Gastos en Kafka. Los tests usan otros (topics y grupos de usar y tirar) con las MISMAS ACLs."""

    movimientos: str = "gastos.movimientos"
    membresias: str = "gastos.membresias"
    sesiones: str = "gastos.sesiones"
    aparcados: str = "estadisticas.aparcados"  # la dead letter queue de estadísticas (la crea crear_topics)
    grupo: str = "estadisticas"  # el consumer group de estadísticas
    grupo_reintentos: str = "estadisticas-reintentos"  # el de `python -m estadisticas.reintentar`

    @property
    def eventos(self) -> tuple[str, str, str]:
        return (self.movimientos, self.membresias, self.sesiones)


@dataclass(frozen=True)
class Permiso:
    recurso: str  # "topic", "group" o "cluster"
    nombre: str  # "*" (literal) es cualquiera
    operaciones: tuple[str, ...]  # READ, WRITE, DESCRIBE, DELETE, DESCRIBE_CONFIGS… (AclOperation)


def _relay(n: Nombres) -> list[Permiso]:
    # Escribir los eventos del outbox, y nada más: ni leerlos, ni crear topics, ni la DLQ de estadísticas. DESCRIBE va
    # implícito en WRITE; se escribe para que `kafka-acls.sh --list` lo diga claro. El productor es idempotente
    # (enable.idempotence) y no necesita IdempotentWrite sobre el clúster: desde Kafka 3.0 (KIP-679) basta WRITE en un
    # topic (test_el_relay_es_idempotente_sin_permisos_de_cluster)
    return [Permiso("topic", t, ("WRITE", "DESCRIBE")) for t in n.eventos]


def _estadisticas(n: Nombres) -> list[Permiso]:
    return [
        *(Permiso("topic", t, ("READ", "DESCRIBE")) for t in n.eventos),
        # Su DLQ: aparcar (WRITE) y reintentar los aparcados (READ). Crearla no: la crea crear_topics
        Permiso("topic", n.aparcados, ("READ", "WRITE", "DESCRIBE")),
        # Su grupo: consumir y confirmar offsets (READ, que incluye DESCRIBE: la métrica del retraso). DELETE: reconstruir
        # la proyección borra el grupo para volver a leer desde el principio (`python -m estadisticas.reconstruir`)
        Permiso("group", n.grupo, ("READ", "DELETE")),
        Permiso("group", n.grupo_reintentos, ("READ",)),
    ]


def _kafka_ui(_n: Nombres) -> list[Permiso]:
    # El panel de desarrollo: ver topics, mensajes, grupos y la configuración; nunca escribir, crear ni borrar
    return [
        Permiso("topic", "*", ("READ", "DESCRIBE", "DESCRIBE_CONFIGS")),
        Permiso("group", "*", ("DESCRIBE",)),
        Permiso("cluster", "kafka-cluster", ("DESCRIBE", "DESCRIBE_CONFIGS")),
    ]


# usuario → (qué es, sus permisos). Un usuario por servicio lógico, no por proceso: la API, el consumidor y los
# comandos de estadísticas son todos `estadisticas`
ROLES: dict[str, Callable[[Nombres], list[Permiso]]] = {
    "relay": _relay,
    "estadisticas": _estadisticas,
    "kafka-ui": _kafka_ui,
}
USUARIOS: dict[str, str] = {"gastos-relay": "relay", "estadisticas": "estadisticas", "kafka-ui": "kafka-ui"}
# Ejercicio 1: principales que entran con un token (SASL/OAUTHBEARER, listener OAUTH): su `sub`, sin SCRAM. El relay
# con la identidad del 119, gastos-backend. Solo con --oauth
OAUTH: dict[str, str] = {"gastos-backend": "relay"}


def pareja(usuario: str) -> str:
    """Ejercicio 2, rotar sin cortes: cada usuario tiene su pareja con los mismos permisos (gastos-relay ↔
    gastos-relay-b). Durante una rotación existen los dos; el servicio pasa al otro y el viejo se borra."""
    return usuario.removesuffix("-b") if usuario.endswith("-b") else f"{usuario}-b"


def permisos(usuario: str, nombres: Nombres | None = None, rol: str | None = None) -> list[Permiso]:
    """Los permisos de un usuario del catálogo, o de su pareja (o de `rol`, para un usuario de prueba)."""
    return ROLES[rol or {**USUARIOS, **OAUTH}[usuario.removesuffix("-b")]](nombres or Nombres())


def enlaces(usuario: str, lista: list[Permiso]) -> set[AclBinding]:
    """Permiso → AclBinding de confluent-kafka: ALLOW, desde cualquier host, patrón LITERAL."""
    tipos = {"topic": ResourceType.TOPIC, "group": ResourceType.GROUP, "cluster": ResourceType.BROKER}
    return {
        AclBinding(
            tipos[p.recurso],
            p.nombre,
            ResourcePatternType.LITERAL,
            f"User:{usuario}",
            "*",
            AclOperation[op],
            AclPermissionType.ALLOW,
        )
        for p in lista
        for op in p.operaciones
    }


# ── Las contraseñas ──
def variable(usuario: str) -> str:
    """gastos-relay → KAFKA_CONTRASENA_GASTOS_RELAY: la variable con su contraseña (la del entorno de kafka-admin)."""
    return "KAFKA_CONTRASENA_" + usuario.upper().replace("-", "_")


def leer_env(ruta: Path) -> dict[str, str]:
    """Un .env sencillo (CLAVE=valor, sin comillas ni comentarios al final), sin pasar por el entorno del proceso."""
    valores = {}
    for linea in ruta.read_text().splitlines():
        if linea.strip() and not linea.lstrip().startswith("#"):
            clave, _, valor = linea.partition("=")
            valores[clave.strip()] = valor.strip()
    return valores


def contrasenas(entorno: dict[str, str]) -> dict[str, str]:
    """{usuario: contraseña} de los del catálogo (y de sus parejas, durante una rotación) que tienen la suya en el
    entorno: los demás no existen aquí."""
    nombres = [n for u in USUARIOS for n in (u, pareja(u))]
    return {u: entorno[variable(u)] for u in nombres if entorno.get(variable(u))}


# ── La conexión ──
def config(bootstrap: str, usuario: str, contrasena: str, ca: str | Path) -> dict:
    """Lo mismo que usan el relay y estadísticas: SASL_SSL, SCRAM-SHA-512, solo nuestra CA y el nombre comprobado."""
    if not contrasena:
        raise SystemExit(f"Falta la contraseña de Kafka de {usuario}")
    if not Path(ca).is_file():
        raise SystemExit(f"No existe la CA de Kafka: {ca} (uv run infra/ca/crear.py desarrollo)")
    return {
        "bootstrap.servers": bootstrap,
        "security.protocol": "SASL_SSL",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": usuario,
        "sasl.password": contrasena,
        "ssl.ca.location": str(ca),
        "ssl.endpoint.identification.algorithm": "https",
        "client.id": "gastos-aprovisionar",
    }


def puede_conectar(base: dict, usuario: str, contrasena: str, timeout: float = 5) -> bool:
    """¿Autentica `usuario` con `contrasena`? (Sin ACLs basta: pedir metadatos no necesita ninguna.)"""
    errores: list = []
    cliente = AdminClient(
        {**base, "sasl.username": usuario, "sasl.password": contrasena, "log_level": 0, "error_cb": errores.append}
    )
    try:
        cliente.list_topics(timeout=timeout)
        return True
    except KafkaException:
        return False


# ── El plan: lo que hay frente a lo que tiene que haber ──
@dataclass
class Plan:
    usuarios_nuevos: dict[str, str] = field(default_factory=dict)  # usuario → contraseña (crear o cambiar)
    usuarios_al_dia: list[str] = field(default_factory=list)
    usuarios_sobrantes: list[str] = field(default_factory=list)
    acls_nuevas: set[AclBinding] = field(default_factory=set)
    acls_sobrantes: set[AclBinding] = field(default_factory=set)

    def vacio(self) -> bool:
        return not (self.usuarios_nuevos or self.usuarios_sobrantes or self.acls_nuevas or self.acls_sobrantes)


def acls_de(admin: AdminClient, usuario: str | None) -> set[AclBinding]:
    filtro = AclBindingFilter(
        ResourceType.ANY,
        None,
        ResourcePatternType.ANY,
        f"User:{usuario}" if usuario else None,
        None,
        AclOperation.ANY,
        AclPermissionType.ANY,
    )
    return set(admin.describe_acls(filtro, request_timeout=15).result())


def usuarios_scram(admin: AdminClient) -> set[str]:
    return set(admin.describe_user_scram_credentials(request_timeout=15).result())


def planificar(
    admin: AdminClient,
    base: dict,
    claves: dict[str, str],
    *,
    nombres: Nombres | None = None,
    roles: dict[str, str] | None = None,
    podar: bool = False,
    oauth: bool = False,
) -> Plan:
    """`claves`: {usuario: contraseña} de los que tienen que existir; `roles`: {usuario: rol} si no son los del
    catálogo (los tests). Sin `podar`, lo que no es de estos usuarios no se mira. `oauth`: también las ACLs de los
    principales de OAUTHBEARER (ejercicio 1)."""
    roles = roles or {u: USUARIOS[u.removesuffix("-b")] for u in claves}
    if oauth:
        roles = {**roles, **OAUTH}
    plan = Plan()
    existentes = usuarios_scram(admin)
    for usuario, contrasena in claves.items():
        if usuario in existentes and puede_conectar(base, usuario, contrasena):
            plan.usuarios_al_dia.append(usuario)
        else:
            plan.usuarios_nuevos[usuario] = contrasena
    for usuario, rol in roles.items():
        deseadas = enlaces(usuario, permisos(usuario, nombres, rol))
        actuales = acls_de(admin, usuario)
        plan.acls_nuevas |= deseadas - actuales
        plan.acls_sobrantes |= actuales - deseadas
    # Ejercicio 2: la pareja de un usuario que ya no tiene contraseña es el usuario viejo de una rotación terminada
    for usuario in claves:
        vieja = pareja(usuario)
        if vieja not in claves and vieja in existentes:
            plan.usuarios_sobrantes.append(vieja)
            plan.acls_sobrantes |= acls_de(admin, vieja)
    if podar:
        conocidos = set(roles) | {ADMIN, BROKER}
        plan.usuarios_sobrantes = sorted(set(plan.usuarios_sobrantes) | (existentes - conocidos))
        plan.acls_sobrantes |= {a for a in acls_de(admin, None) if a.principal.removeprefix("User:") not in conocidos}
    return plan


def ejecutar(admin: AdminClient, plan: Plan) -> None:
    if plan.usuarios_nuevos:
        info = ScramCredentialInfo(ScramMechanism.SCRAM_SHA_512, ITERACIONES)
        cambios = [UserScramCredentialUpsertion(u, info, c.encode()) for u, c in plan.usuarios_nuevos.items()]
        for f in admin.alter_user_scram_credentials(cambios, request_timeout=15).values():
            f.result()
    if plan.acls_nuevas:
        for f in admin.create_acls(list(plan.acls_nuevas), request_timeout=15).values():
            f.result()
    if plan.acls_sobrantes:
        # Un filtro EXACTO por ACL: borra esa y ninguna más
        filtros = [
            AclBindingFilter(
                a.restype, a.name, a.resource_pattern_type, a.principal, a.host, a.operation, a.permission_type
            )
            for a in plan.acls_sobrantes
        ]
        for f in admin.delete_acls(filtros, request_timeout=15).values():
            f.result()
    if plan.usuarios_sobrantes:
        borrar = [UserScramCredentialDeletion(u, ScramMechanism.SCRAM_SHA_512) for u in plan.usuarios_sobrantes]
        for f in admin.alter_user_scram_credentials(borrar, request_timeout=15).values():
            f.result()


def esperar_credencial(base: dict, usuario: str, contrasena: str, limite: float = 15) -> None:
    """Una credencial SCRAM nueva llega al broker por sus metadatos: unos milisegundos después de aceptarla."""
    fin = time.monotonic() + limite
    while not puede_conectar(base, usuario, contrasena, timeout=2):
        if time.monotonic() > fin:
            raise TimeoutError(f"{usuario}: la credencial SCRAM no se ha activado en {limite:.0f} s")
        time.sleep(0.2)


def _texto(a: AclBinding) -> str:
    recurso = "cluster" if a.restype == ResourceType.BROKER else a.restype.name.lower()  # BROKER es el clúster
    return f"{a.principal} {a.operation.name} {recurso} {a.name}"


def resumen(plan: Plan) -> list[str]:
    """Lo que hace el plan, sin contraseñas."""
    lineas = [f"usuario {u}: contraseña al día" for u in sorted(plan.usuarios_al_dia)]
    lineas += [f"usuario {u}: credencial SCRAM-SHA-512 nueva" for u in sorted(plan.usuarios_nuevos)]
    lineas += [f"usuario {u}: se borra (ya no tiene contraseña aquí)" for u in plan.usuarios_sobrantes]
    lineas += [f"+ ACL {_texto(a)}" for a in sorted(plan.acls_nuevas, key=_texto)]
    lineas += [f"- ACL {_texto(a)}" for a in sorted(plan.acls_sobrantes, key=_texto)]
    return lineas


# ── Desarrollo: las contraseñas y los .env de cada pieza ──
def _escribir(ruta: Path, contenido: str) -> None:
    temporal = ruta.with_name(f".{ruta.name}.nuevo")
    fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(contenido)
    os.replace(temporal, ruta)


def preparar_desarrollo(salida: Path | None = None) -> list[Path]:
    """contrasenas.env (la fuente: se generan las que falten y nunca se cambian las que hay) y, a partir de ella, el
    .env de cada pieza. Todo 0600 en un directorio 0700, fuera del repositorio."""
    salida = salida or DESARROLLO
    salida.mkdir(parents=True, exist_ok=True)
    os.chmod(salida, 0o700)
    fuente = salida / "contrasenas.env"
    valores = leer_env(fuente) if fuente.exists() else {}
    for clave in ["KAFKA_ADMIN_CONTRASENA", *(variable(u) for u in USUARIOS)]:
        valores.setdefault(clave, secrets.token_urlsafe(24))  # 32 caracteres [A-Za-z0-9_-]
    cabecera = "# Generado por infra/kafka/aprovisionar.py desarrollo: contraseñas SOLO de desarrollo, fuera del repo\n"
    v = valores
    ui = f'org.apache.kafka.common.security.scram.ScramLoginModule required username="kafka-ui" password="{v[variable("kafka-ui")]}";'
    archivos = {
        "contrasenas.env": "".join(f"{k}={x}\n" for k, x in sorted(v.items())),
        # El broker: solo la del admin, para formatear la primera vez (arrancar.sh)
        "broker.env": f"ADMIN_CONTRASENA={v['KAFKA_ADMIN_CONTRASENA']}\n",
        # Django: crear_topics como admin, y el relay con su usuario (config/settings/dev.py y test.py los leen)
        "admin.env": f"KAFKA_ADMIN_USUARIO={ADMIN}\nKAFKA_ADMIN_CONTRASENA={v['KAFKA_ADMIN_CONTRASENA']}\n",
        "relay.env": f"KAFKA_USUARIO=gastos-relay\nKAFKA_CONTRASENA={v[variable('gastos-relay')]}\n",
        # Estadísticas (estadisticas/ajustes.py lo lee después de su .env)
        "estadisticas.env": f"KAFKA_USUARIO=estadisticas\nKAFKA_CONTRASENA={v[variable('estadisticas')]}\n",
        # kafka-ui (compose.eventos.yaml): su JAAS, con su usuario de solo lectura
        "kafka-ui.env": f"KAFKA_CLUSTERS_0_PROPERTIES_SASL_JAAS_CONFIG={ui}\n",
    }
    escritos = []
    for nombre, contenido in archivos.items():
        _escribir(salida / nombre, cabecera + contenido)
        escritos.append(salida / nombre)
    return escritos


# ── Órdenes ──
def _origen(args) -> tuple[dict, dict[str, str]]:
    """(config del admin, {usuario: contraseña}) del directorio de desarrollo o del entorno (producción)."""
    if args.desde:
        entorno = leer_env(Path(args.desde) / "contrasenas.env")
        ca = args.ca or os.environ.get("KAFKA_CA") or CA_DESARROLLO
    else:
        entorno = dict(os.environ)
        ca = args.ca or os.environ.get("KAFKA_CA", "")
        if not ca:
            raise SystemExit("Falta KAFKA_CA (el certificado de la CA interna)")
    bootstrap = args.bootstrap or os.environ.get("KAFKA_BOOTSTRAP_SERVERS") or "localhost:9092"
    return config(bootstrap, ADMIN, entorno.get("KAFKA_ADMIN_CONTRASENA", ""), ca), contrasenas(entorno)


def _orden_desarrollo(_args) -> int:
    for ruta in preparar_desarrollo():
        print(ruta.relative_to(RAIZ))
    return 0


def _orden_aplicar(args, *, solo_mirar: bool = False) -> int:
    base, claves = _origen(args)
    admin = AdminClient(base)
    try:
        plan = planificar(admin, base, claves, podar=args.podar, oauth=args.oauth)
    except KafkaException as e:
        print(f"❌ No se puede hablar con Kafka como {ADMIN}: {e.args[0].str()}", file=sys.stderr)
        return 2
    for linea in resumen(plan):
        print(linea)
    if solo_mirar:
        return 0 if plan.vacio() else 1
    ejecutar(admin, plan)
    for usuario, contrasena in plan.usuarios_nuevos.items():
        esperar_credencial(base, usuario, contrasena)
    print("✅ Kafka al día" if not plan.vacio() else "✅ Nada que cambiar")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Usuarios SCRAM y ACLs de Kafka (módulo 121)")
    ordenes = p.add_subparsers(dest="orden", required=True)
    ordenes.add_parser("desarrollo", help="contraseñas de desarrollo y los .env de cada pieza en infra/local/kafka/")
    for nombre, ayuda in (("aplicar", "deja usuarios y ACLs como dice el catálogo"), ("comprobar", "solo lo muestra")):
        o = ordenes.add_parser(nombre, help=ayuda)
        o.add_argument("--desde", help="directorio con contrasenas.env (desarrollo); sin él, el entorno")
        o.add_argument("--bootstrap", help="por defecto KAFKA_BOOTSTRAP_SERVERS o localhost:9092")
        o.add_argument("--ca", help="por defecto KAFKA_CA (en desarrollo, la CA de infra/local/ca)")
        o.add_argument("--podar", action="store_true", help="borra también usuarios y ACLs que no son del catálogo")
        o.add_argument("--oauth", action="store_true", help="ejercicio 1: las ACLs de los principales de OAUTHBEARER")
    args = p.parse_args(argv)
    if args.orden == "desarrollo":
        return _orden_desarrollo(args)
    return _orden_aplicar(args, solo_mirar=args.orden == "comprobar")


if __name__ == "__main__":
    sys.exit(main())
