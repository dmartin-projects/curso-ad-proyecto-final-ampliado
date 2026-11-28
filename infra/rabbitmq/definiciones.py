# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""infra/rabbitmq/definiciones.py — los usuarios de RabbitMQ con sus contraseñas, sobre la topología del repositorio
(módulo 122)

    uv run infra/rabbitmq/definiciones.py desarrollo     # contraseñas de desarrollo (las que falten), las definiciones
                                                         # con sus hashes y el .env de cada pieza → infra/local/rabbitmq/
    python3 definiciones.py generar --salida rabbitmq/definitions.json   # producción (desplegar-desde-ssm.sh), con
                                                         # la contraseña de cada usuario en RABBITMQ_CONTRASENA_<USUARIO>

infra/rabbitmq/definitions.json es la topología COMO CÓDIGO, en el formato de definiciones de RabbitMQ: los vhosts,
los usuarios (sin contraseña), sus permisos, los exchanges, las colas, sus bindings y las políticas. El broker la carga
al arrancar (rabbitmq.conf). Ningún servicio declara ni borra nada (`configure ^$`): la topología es infraestructura y
cambia con un commit, no con un despliegue de un servicio.

Este script rellena el `password_hash` de cada usuario: SHA-256 con una sal de 4 bytes, el formato de
rabbit_password_hashing_sha256. El broker guarda solo eso: ni el archivo ni el broker tienen la contraseña. Un usuario
sin contraseña en el entorno no se crea, ni sus permisos (en producción no está `monitor`: no hay panel).

Solo la biblioteca estándar: en la EC2 corre con el python3 del sistema. Las contraseñas no pasan por argv (se verían
en `ps`), sino por el entorno.
"""

from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
TOPOLOGIA = AQUI / "definitions.json"
DESARROLLO = RAIZ / "infra" / "local" / "rabbitmq"  # en .gitignore
SERVICIOS = "/servicios"  # el vhost de los mensajes entre servicios; Celery tiene el suyo, "/"

# El .env de cada pieza de desarrollo: qué usuario y con qué variables lo lee. En producción, las mismas variables
# llegan a cada contenedor por su .env (infra/aws/desplegar-desde-ssm.sh)
PIEZAS = {
    "celery.env": ("gastos-celery", "CELERY_RABBITMQ"),  # todos los procesos de Django (Celery)
    "relay.env": ("gastos-comandos", "RABBITMQ_COMANDOS"),  # el relay del outbox: publica los encargos
    "respuestas.env": ("gastos-respuestas", "RABBITMQ_RESPUESTAS"),  # escuchar_respuestas_maquetador
    "maquetador.env": ("maquetador", "MAQUETADOR_RABBITMQ"),  # el maquetador (python -m maquetador.cola)
}


def variable(usuario: str) -> str:
    """RABBITMQ_CONTRASENA_GASTOS_CELERY…: de dónde lee `generar` la contraseña de cada usuario."""
    return "RABBITMQ_CONTRASENA_" + usuario.upper().replace("-", "_")


def topologia() -> dict:
    return json.loads(TOPOLOGIA.read_text())


def usuarios(defs: dict) -> list[str]:
    return [u["name"] for u in defs["users"]]


def hash_de(contrasena: str, sal: bytes | None = None) -> str:
    """rabbit_password_hashing_sha256: base64(sal + SHA-256(sal + contraseña)), con 4 bytes de sal."""
    sal = secrets.token_bytes(4) if sal is None else sal
    return base64.b64encode(sal + hashlib.sha256(sal + contrasena.encode()).digest()).decode()


def con_contrasenas(defs: dict, contrasenas: dict[str, str]) -> dict:
    """Las definiciones con el hash de cada contraseña. Los usuarios sin contraseña, fuera (y sus permisos)."""
    resultado = copy.deepcopy(defs)
    resultado["users"] = [
        {**u, "password_hash": hash_de(contrasenas[u["name"]])} for u in defs["users"] if contrasenas.get(u["name"])
    ]
    presentes = {u["name"] for u in resultado["users"]}
    resultado["permissions"] = [p for p in defs["permissions"] if p["user"] in presentes]
    return resultado


def con_vhost(defs: dict, nuevo: str, de: str = SERVICIOS) -> dict:
    """Las mismas definiciones del vhost `de` en otro vhost (los tests: cada uno en el suyo, de usar y tirar). Solo lo
    de ese vhost: ni el de Celery ni los usuarios (los permisos sí, en el vhost nuevo)."""
    resultado = {k: [] for k in ("vhosts", "permissions", "policies", "queues", "exchanges", "bindings")}
    resultado["vhosts"] = [{"name": nuevo}]
    for clave in ("permissions", "policies", "queues", "exchanges", "bindings"):
        resultado[clave] = [{**o, "vhost": nuevo} for o in defs[clave] if o["vhost"] == de]
    return resultado


def leer_env(ruta: Path) -> dict[str, str]:
    valores = {}
    if ruta.is_file():
        for linea in ruta.read_text().splitlines():
            if linea.strip() and not linea.lstrip().startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip()
    return valores


def _escribir(ruta: Path, contenido: str) -> None:
    """0600 desde que nace (y se reemplaza de golpe): ni un instante legible para otros usuarios del equipo."""
    temporal = ruta.with_name(f".{ruta.name}.nuevo")
    fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(contenido)
    os.chmod(temporal, 0o600)
    os.replace(temporal, ruta)


def nueva_contrasena() -> str:
    return secrets.token_urlsafe(24)  # 32 caracteres [A-Za-z0-9_-]: sin nada que escapar en una URL amqps://


def desarrollo(directorio: Path = DESARROLLO) -> dict[str, str]:
    """Las contraseñas que falten (las que hay no cambian), las definiciones con sus hashes y el .env de cada pieza."""
    directorio.mkdir(parents=True, exist_ok=True)
    os.chmod(directorio, 0o700)
    archivo = directorio / "contrasenas.env"
    contrasenas = {u: v for u, v in leer_env(archivo).items() if v}
    definiciones = directorio / "definitions.json"
    if definiciones.is_dir():
        # El broker arrancó antes que esto: Docker monta un archivo que no existe creando una CARPETA en su sitio. Vacía,
        # no hay nada que perder (si no lo está, rmdir falla y no se toca)
        print(f"{definiciones} era una carpeta (la crea Docker si rabbitmq arranca antes): la quito", file=sys.stderr)
        definiciones.rmdir()
    defs = topologia()
    for u in usuarios(defs):
        contrasenas.setdefault(u, nueva_contrasena())
    _escribir(archivo, "".join(f"{u}={contrasenas[u]}\n" for u in usuarios(defs)))
    _escribir(definiciones, json.dumps(con_contrasenas(defs, contrasenas), indent=2) + "\n")
    # El broker lee las definiciones con su usuario (otro uid): el archivo, legible dentro del 0700
    os.chmod(definiciones, 0o644)
    for nombre, (usuario, prefijo) in PIEZAS.items():
        _escribir(directorio / nombre, f"{prefijo}_USUARIO={usuario}\n{prefijo}_CONTRASENA={contrasenas[usuario]}\n")
    return contrasenas


def generar(salida: Path, entorno: dict[str, str] | None = None) -> list[str]:
    """Las definiciones de producción, con las contraseñas de RABBITMQ_CONTRASENA_<USUARIO>. Devuelve los usuarios."""
    entorno = os.environ if entorno is None else entorno
    defs = topologia()
    contrasenas = {u: entorno.get(variable(u), "") for u in usuarios(defs)}
    resultado = con_contrasenas(defs, contrasenas)
    salida.parent.mkdir(parents=True, exist_ok=True)
    _escribir(salida, json.dumps(resultado, indent=2) + "\n")
    os.chmod(salida, 0o644)  # lo lee el broker (otro uid); el directorio que lo contiene es 0700
    return [u["name"] for u in resultado["users"]]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Las definiciones de RabbitMQ con las contraseñas (módulo 122)")
    ordenes = p.add_subparsers(dest="orden", required=True)
    ordenes.add_parser("desarrollo", help="contraseñas y definiciones de desarrollo en infra/local/rabbitmq/")
    g = ordenes.add_parser("generar", help="definiciones con las contraseñas de RABBITMQ_CONTRASENA_<USUARIO>")
    g.add_argument("--salida", required=True)
    g.add_argument("--exigir", action="append", default=[], help="usuario que tiene que estar (repetible)")
    args = p.parse_args(argv)
    if args.orden == "desarrollo":
        desarrollo()
        print(f"Definiciones y contraseñas de desarrollo en {DESARROLLO.relative_to(RAIZ)}/ (sin enseñar ninguna)")
        return 0
    presentes = generar(Path(args.salida))
    if faltan := sorted(set(args.exigir) - set(presentes)):
        print(f"❌ Sin contraseña: {', '.join(faltan)} ({', '.join(variable(u) for u in faltan)})", file=sys.stderr)
        return 1
    print(f"{args.salida}: {', '.join(presentes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
