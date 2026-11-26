"""infra/rabbitmq/pruebas.py — un vhost de usar y tirar con la topología de verdad, para los tests (módulo 122)

Lo importan los tests de Django y los del maquetador (como infra/ca/crear.py). Contra el broker de desarrollo
(compose.yaml; en el CI, el mismo): cada test tiene su vhost con las MISMAS colas, exchanges, políticas y permisos que
/servicios (definiciones.con_vhost), y los usuarios del catálogo con sus contraseñas de desarrollo. Nadie más usa ese
vhost, así que un test puede llenar y vaciar colas sin pisar a otro (ni al maquetador que tengas arrancado).

El broker no tiene un usuario administrador: los vhosts se crean y se borran con rabbitmqctl dentro del contenedor
(docker compose exec), como en producción se opera. Solo la biblioteca estándar.
"""

from __future__ import annotations

import json
import os
import socket
import ssl
import subprocess
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
CA = RAIZ / "infra" / "local" / "ca" / "ca" / "ca.crt"
HOST, PUERTO = os.environ.get("RABBITMQ_HOST", "localhost"), int(os.environ.get("RABBITMQ_PUERTO", "5671"))
PANEL_PUERTO = int(os.environ.get("RABBITMQ_PANEL_PUERTO", "15671"))  # el panel de desarrollo, también con TLS


def _definiciones():
    import importlib.util

    spec = importlib.util.spec_from_file_location("definiciones_rabbitmq", AQUI / "definiciones.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


definiciones = _definiciones()


def exigido() -> bool:
    """RABBITMQ_EXIGIR=1 (el CI): un test de RabbitMQ que se salta es un fallo."""
    return os.environ.get("RABBITMQ_EXIGIR", "") == "1"


def disponible() -> str | None:
    """None si hay broker con TLS en HOST:PUERTO, la CA de desarrollo y sus contraseñas; si no, por qué no."""
    if not CA.is_file() or not (definiciones.DESARROLLO / "contrasenas.env").is_file():
        return "sin la CA o las contraseñas de desarrollo (crear.py y definiciones.py desarrollo)"
    try:
        contexto = ssl.create_default_context(cafile=str(CA))
        with socket.create_connection((HOST, PUERTO), timeout=2) as s, contexto.wrap_socket(s, server_hostname=HOST):
            return None
    except OSError as e:
        return f"sin RabbitMQ con TLS en {HOST}:{PUERTO} (compose.yaml): {e}"


def contrasenas() -> dict[str, str]:
    return definiciones.leer_env(definiciones.DESARROLLO / "contrasenas.env")


def rabbitmqctl(*argumentos: str, entrada: str | None = None, timeout: float = 60) -> str:
    orden = ["docker", "compose", "-f", str(RAIZ / "compose.yaml"), "exec", "-T", "rabbitmq", "rabbitmqctl", *argumentos]
    resultado = subprocess.run(orden, input=entrada, capture_output=True, text=True, timeout=timeout, check=False)
    if resultado.returncode != 0:
        raise RuntimeError(f"rabbitmqctl {' '.join(argumentos)}: {resultado.stderr.strip() or resultado.stdout.strip()}")
    return resultado.stdout


def crear_vhost(prefijo: str = "/pruebas") -> str:
    """Un vhost nuevo con la topología y los permisos de /servicios. Espera a que la importación (asíncrona) termine."""
    vhost = f"{prefijo}-{uuid.uuid4().hex[:10]}"
    defs = definiciones.con_vhost(definiciones.topologia(), vhost)
    rabbitmqctl("import_definitions", entrada=json.dumps(defs))
    colas = {q["name"] for q in defs["queues"]}
    for _ in range(100):
        salida = rabbitmqctl("-q", "list_queues", "-p", vhost, "name", "--no-table-headers", timeout=30)
        if colas <= {linea.strip() for linea in salida.splitlines()}:
            return vhost
        time.sleep(0.2)
    raise RuntimeError(f"{vhost}: la topología no ha aparecido")


def borrar_vhost(vhost: str) -> None:
    rabbitmqctl("-q", "delete_vhost", vhost)
