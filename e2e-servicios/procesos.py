# e2e-servicios/procesos.py — el E2E entre servicios con los servicios como PROCESOS de este equipo (módulo 124)
#
#   docker compose -p gastos-e2e -f compose.yaml -f compose.eventos.yaml -f compose.observabilidad.yaml \
#     -f compose.test.yaml up -d --wait db redis rabbitmq kafka s3 collector tempo prometheus loki
#   uv run infra/kafka/aprovisionar.py aplicar --desde infra/local/kafka     # los usuarios y ACLs de Kafka
#   docker compose -p gastos-e2e -f compose.yaml exec -T db createdb -U gastos gastos_e2e     # una vez
#   uv run --project e2e-servicios python e2e-servicios/procesos.py --y-probar
# (la orden del CI, .github/workflows/ci.yml; con lo de desarrollo parado: -p gastos-e2e usa los mismos puertos)
#
# Los brokers (RabbitMQ con TLS y sus usuarios, Kafka con SASL_SSL y sus ACLs), el S3 y la observabilidad son los de
# Docker (compose.test.yaml); Django, el maquetador y estadísticas, procesos con SU código y SU entorno de uv, como en
# el Dev Container (módulo 00). Con la misma seguridad que en producción: mTLS con la CA de desarrollo entre Django, el
# maquetador y estadísticas; los tokens de servicio (private_key_jwt) y el token exchange del authorization server de
# Django; los usuarios de RabbitMQ y de Kafka de desarrollo. Todos exportan su telemetría al collector del E2E, que
# escribe cada span en salida/trazas.jsonl.
#
# Lo que hace, en orden: las claves de usar y tirar (salida/claves.env), las bases de datos (migrate + seed; alembic),
# los topics, el bucket, gastos-backend registrado con su política de token exchange, y los 10 procesos. Con
# --y-probar, pasa tests/ contra ellos y los para; sin él, se quedan en marcha hasta Ctrl-C (para mirar Grafana).
#
# Lo que NO prueba (y sí probaría el mismo test contra contenedores): las imágenes (Dockerfile, usuario sin
# privilegios, read_only, límites de memoria) ni la red interna de Docker con sus nombres. Ver salida/contexto.json.
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = Path(__file__).resolve().parent / "salida"
CA = RAIZ / "infra" / "local" / "ca"
PUERTOS = {
    "web": int(os.environ.get("E2E_PUERTO_WEB", 8124)),
    "estadisticas_api": int(os.environ.get("E2E_PUERTO_ESTADISTICAS", 8224)),
    "interno": int(os.environ.get("E2E_PUERTO_INTERNO", 8543)),
    "grpc": int(os.environ.get("E2E_PUERTO_GRPC", 50124)),
    "grpc_salud": int(os.environ.get("E2E_PUERTO_GRPC_SALUD", 50125)),
}
RABBITMQ_PUERTO = os.environ.get("RABBITMQ_PUERTO", "5671")
KAFKA = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
S3 = os.environ.get("E2E_S3", "http://localhost:9000")
OTLP = os.environ.get("E2E_OTLP", "http://localhost:4318")
DJANGO_DB = os.environ.get("E2E_DATABASE_URL", "postgres://gastos:gastos@localhost:5432/gastos_e2e")
ESTADISTICAS_DB = os.environ.get(
    "E2E_ESTADISTICAS_DATABASE_URL", "postgresql+psycopg://gastos:gastos@localhost:5432/estadisticas_e2e"
)
REDIS = os.environ.get("E2E_REDIS_URL", "redis://localhost:6379/14")
WEB = f"http://localhost:{PUERTOS['web']}"
EMISOR = f"{WEB}/api/oauth"


def comun(servicio: str) -> dict:
    """Lo de todos: OpenTelemetry al collector del E2E (con lotes cortos: el test espera las trazas), logs en JSON."""
    return {
        "PATH": os.environ["PATH"],
        "HOME": os.environ.get("HOME", "/tmp"),
        "OTEL_ENABLED": "true",
        "OTEL_SERVICE_NAME": servicio,
        "OTEL_EXPORTER_OTLP_ENDPOINT": OTLP,
        "OTEL_BSP_SCHEDULE_DELAY": "500",
        "OTEL_BLRP_SCHEDULE_DELAY": "500",
        "OTEL_METRIC_EXPORT_INTERVAL": "5000",
        "OTEL_RESOURCE_ATTRIBUTES": "deployment.environment.name=e2e",
        "LOG_FORMAT": "json",
        **{k: v for k, v in os.environ.items() if k in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "UV_CACHE_DIR")},
    }


def django(servicio: str, claves: dict) -> dict:
    return comun(servicio) | claves | {
        "DJANGO_SETTINGS_MODULE": "config.settings.dev",
        "DJANGO_SECRET_KEY": "e2e-no-es-secreto",
        "DATABASE_URL": DJANGO_DB,
        "REDIS_URL": REDIS,
        "MFA_CLAVES": "ZGV2LW5vLXVzYXItZW4tcHJvZHVjY2lvbi0wMTIzNDU=",
        "OAUTH_ISSUER": EMISOR,
        "S3_ENDPOINT_URL": S3,
        "RABBITMQ_PUERTO": RABBITMQ_PUERTO,
        "KAFKA_BOOTSTRAP_SERVERS": KAFKA,
        "INFORMES_MAQUETADOR": "cola",  # el de producción: lo síncrono (vista previa) por gRPC; el informe, por la cola
        "MAQUETADOR_GRPC_DESTINO": f"localhost:{PUERTOS['grpc']}",
        "INFORMES_ESTADISTICAS_URL": f"https://localhost:{PUERTOS['interno']}",
        "METRICAS_GLOBALES": "false",
    }  # fmt: skip


def maquetador(servicio: str) -> dict:
    contrasena = _leer_env(RAIZ / "infra" / "local" / "rabbitmq" / "maquetador.env")["MAQUETADOR_RABBITMQ_CONTRASENA"]
    return comun(servicio) | {
        "MAQUETADOR_DIRECCION": f"127.0.0.1:{PUERTOS['grpc']}",
        "MAQUETADOR_DIRECCION_SALUD": f"127.0.0.1:{PUERTOS['grpc_salud']}",
        "MAQUETADOR_TLS_DIR": str(CA / "maquetador"),
        "MAQUETADOR_EMISOR": EMISOR,
        "MAQUETADOR_JWKS_URL": f"{EMISOR}/.well-known/jwks.json",
        "MAQUETADOR_ENTREGAS": json.dumps([f"{S3}/gastos/informes/"]),
        "MAQUETADOR_RABBITMQ_PUERTO": RABBITMQ_PUERTO,
        "MAQUETADOR_RABBITMQ_CONTRASENA": contrasena,
        "MAQUETADOR_PROCESOS": "1",
    }  # fmt: skip


def estadisticas(servicio: str) -> dict:
    kafka = _leer_env(RAIZ / "infra" / "local" / "kafka" / "estadisticas.env")
    return comun(servicio) | kafka | {
        "DATABASE_URL": ESTADISTICAS_DB,
        "KAFKA_BOOTSTRAP_SERVERS": KAFKA,
        "KAFKA_CA": str(CA / "estadisticas" / "ca.crt"),
        "JWT_JWKS_URL": f"{WEB}/api/v1/auth/jwks/",
        "OAUTH_EMISOR": EMISOR,
        "OAUTH_JWKS_URL": f"{EMISOR}/.well-known/jwks.json",
        "INTERNO_TLS_DIR": str(CA / "estadisticas"),
        "INTERNO_PUERTO": str(PUERTOS["interno"]),
    }  # fmt: skip


def _leer_env(archivo: Path) -> dict:
    return dict(
        linea.split("=", 1) for linea in archivo.read_text().splitlines() if "=" in linea and not linea.startswith("#")
    )


def ejecutar(orden: list[str], *, cwd: Path, entorno: dict, capturar=False) -> str:
    r = subprocess.run(["uv", "run", "-q", *orden], cwd=cwd, env=entorno, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Falló {' '.join(orden)} en {cwd.name}:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}")
    return r.stdout if capturar else ""


def claves() -> dict:
    """Las claves de Django (la de la SPA, la de OIDC y la de gastos-backend), nuevas en cada E2E."""
    base = comun("gastos-claves") | {"DJANGO_SETTINGS_MODULE": "config.settings.dev", "DJANGO_SECRET_KEY": "e2e",
                                      "DATABASE_URL": DJANGO_DB, "OTEL_ENABLED": "false"}  # fmt: skip
    salida = ""
    for orden in (["generar_clave_jwt"], ["generar_clave_oidc"],
                  ["generar_clave_de_servicio", "--jwks", str(SALIDA / "gastos-backend.jwks.json")]):  # fmt: skip
        salida += ejecutar(["python", "manage.py", *orden], cwd=RAIZ / "backend", entorno=base, capturar=True)
    encontradas = dict(re.findall(r'^([A-Z_]+)="?(.*?)"?$', salida, re.MULTILINE))
    (SALIDA / "claves.env").write_text("".join(f"{k}=…\n" for k in encontradas))  # solo los nombres: no se guardan
    return encontradas


def preparar(c: dict) -> None:
    entorno = django("gastos-preparar", c) | {"OTEL_ENABLED": "false"}
    b = RAIZ / "backend"
    for orden in (
        ["migrate", "--noinput", "-v", "0"],
        ["flush", "--noinput"],  # cada E2E desde cero (la base de datos es suya: gastos_e2e)
        ["seed", "--movimientos", "120", "--forzar"],  # demo@example.com, su hogar y movimientos (por los use cases)
        ["crear_topics"],
        ["crear_cliente_oauth", "Gastos (backend)", "--tipo", "servicio", "--client-id", "gastos-backend",
         "--scopes", "maquetador:maquetar estadisticas:informes",
         "--audiencia", "https://maquetador.gastos.internal=maquetador:maquetar",
         "--audiencia", "https://estadisticas.gastos.internal=estadisticas:informes",
         "--intercambio", "https://estadisticas.gastos.internal=gastos:leer",
         "--jwks", str(SALIDA / "gastos-backend.jwks.json")],
    ):  # fmt: skip
        ejecutar(["python", "manage.py", *orden], cwd=b, entorno=entorno)
    codigo = (
        f"import boto3; s3 = boto3.client('s3', endpoint_url='{S3}', aws_access_key_id='rustfs', "
        "aws_secret_access_key='rustfs12345', region_name='us-east-1')\n"
        "nombres = [x['Name'] for x in s3.list_buckets().get('Buckets', [])]\n"
        "'gastos' in nombres or s3.create_bucket(Bucket='gastos')"
    )
    ejecutar(["python", "-c", codigo], cwd=b, entorno=entorno)
    e = RAIZ / "estadisticas"
    ejecutar(["python", "-c", _CREAR_BD_ESTADISTICAS.format(url=ESTADISTICAS_DB)], cwd=e, entorno=estadisticas("x"))
    ejecutar(["alembic", "upgrade", "head"], cwd=e, entorno=estadisticas("estadisticas-migrate"))


_CREAR_BD_ESTADISTICAS = """
import psycopg
from sqlalchemy.engine import make_url
u = make_url("{url}")
with psycopg.connect(host=u.host, port=u.port, user=u.username, password=u.password, dbname="postgres",
                     autocommit=True) as c:
    c.execute(f'DROP DATABASE IF EXISTS "{{u.database}}" WITH (FORCE)')
    c.execute(f'CREATE DATABASE "{{u.database}}"')
"""


def procesos(c: dict) -> dict[str, tuple[list[str], Path, dict]]:
    b, m, e = RAIZ / "backend", RAIZ / "maquetador", RAIZ / "estadisticas"
    return {
        "gastos-web": (["gunicorn", "config.asgi:application", "--worker-class", "uvicorn_worker.UvicornWorker",
                        "--bind", f"127.0.0.1:{PUERTOS['web']}", "--workers", "1", "--no-control-socket"],
                       b, django("gastos-web", c)),
        "gastos-worker": (["celery", "-A", "config", "worker", "-l", "info", "-Q", "default", "-c", "1",
                           "-n", "default@e2e"], b, django("gastos-worker", c)),
        "gastos-relay": (["python", "manage.py", "publicar_eventos"], b, django("gastos-relay", c)),
        "gastos-informes-respuestas": (["python", "manage.py", "escuchar_respuestas_maquetador"], b,
                                       django("gastos-informes-respuestas", c)),
        "gastos-beat-metricas": (["python", "manage.py", "shell", "-c", _SOLO_METRICAS], b,
                                 django("gastos-beat", c) | {"METRICAS_GLOBALES": "true"}),
        "maquetador": (["python", "-m", "maquetador.grpc"], m, maquetador("maquetador")),
        "maquetador-cola": (["python", "-m", "maquetador.cola"], m, maquetador("maquetador-cola")),
        "estadisticas-interno": (["python", "-m", "estadisticas.interno"], e, estadisticas("estadisticas-interno")),
        "estadisticas-api": (["uvicorn", "estadisticas.api:app", "--host", "127.0.0.1",
                              "--port", str(PUERTOS["estadisticas_api"])], e, estadisticas("estadisticas-api")),
        "estadisticas-consumidor": (["python", "-m", "estadisticas.consumidor"], e,
                                    estadisticas("estadisticas-consumidor")),
    }  # fmt: skip


# Beat exporta las métricas globales (el estado de los circuitos, el outbox…) y programa tareas; en el E2E solo hace
# falta lo primero: un proceso que carga Django con METRICAS_GLOBALES=true y espera
_SOLO_METRICAS = "import time\nwhile True: time.sleep(60)"


# 180 s: la primera vez cada entorno compila su bytecode mientras arrancan los diez procesos, y en una máquina de 2 CPU
# la API de estadísticas llegó a tardar más de 90 s en contestar. Sin error en su log, es que no le dio tiempo.
def esperar(url: str, *, segundos: float = 180, **kwargs) -> None:
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        try:
            with urllib.request.urlopen(url, timeout=2, **kwargs):
                return
        except OSError:
            time.sleep(0.5)
    sys.exit(f"{url} no contesta en {segundos} s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--y-probar", action="store_true", help="pasa los tests y lo para todo")
    args = parser.parse_args()
    for senal in (signal.SIGTERM, signal.SIGINT):  # también en segundo plano (ahí SIGINT llega ignorado)
        signal.signal(senal, lambda *_: sys.exit(130))
    # salida/ es también el volumen del collector: se vacía por dentro, sin borrarla (ni trazas.jsonl, que el collector
    # tiene abierto; cada traza tiene su trace_id, así que lo de antes no estorba)
    SALIDA.mkdir(exist_ok=True)
    for viejo in SALIDA.iterdir():
        if viejo.name != "trazas.jsonl":
            shutil.rmtree(viejo) if viejo.is_dir() else viejo.unlink()
    (SALIDA / "logs").mkdir()
    print("Claves y bases de datos…", flush=True)
    c = claves()
    preparar(c)
    vivos: dict[str, subprocess.Popen] = {}
    try:
        for nombre, (orden, cwd, entorno) in procesos(c).items():
            log = open(SALIDA / "logs" / f"{nombre}.log", "w")  # noqa: SIM115 — abierto mientras vive el proceso
            vivos[nombre] = subprocess.Popen(["uv", "run", "-q", *orden], cwd=cwd, env=entorno, stdout=log,
                                             stderr=subprocess.STDOUT, start_new_session=True)  # fmt: skip
        esperar(f"{WEB}/health/live/")
        esperar(f"http://localhost:{PUERTOS['estadisticas_api']}/estadisticas/v1/salud")
        time.sleep(5)  # los consumidores (Celery, la cola, Kafka) conectan
        muertos = [n for n, p in vivos.items() if p.poll() is not None]
        if muertos:
            sys.exit(f"Se han parado: {muertos} (salida/logs/)")
        contexto = {
            "web": WEB,
            "estadisticas_api": f"http://localhost:{PUERTOS['estadisticas_api']}",
            "interno": f"https://localhost:{PUERTOS['interno']}",
            "tls": {"backend": str(CA / "backend")},
            "trazas": str(SALIDA / "trazas.jsonl"),
            "logs": str(SALIDA / "logs"),
            "usuario": {"email": "demo@example.com", "password": "demo12345-demo"},
            "modo": "procesos",
            "pids": {n: p.pid for n, p in vivos.items()},
        }
        (SALIDA / "contexto.json").write_text(json.dumps(contexto, indent=2))
        print(f"En marcha: {', '.join(vivos)}", flush=True)
        if args.y_probar:
            entorno = os.environ | {"E2E_CONTEXTO": str(SALIDA / "contexto.json")}
            r = subprocess.run(["uv", "run", "-q", "pytest", "-v"], cwd=Path(__file__).parent, env=entorno)
            sys.exit(r.returncode)
        signal.pause()
    finally:
        for p in vivos.values():
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
        for p in vivos.values():
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)


if __name__ == "__main__":
    main()
