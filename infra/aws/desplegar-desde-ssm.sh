#!/usr/bin/env bash
# infra/aws/desplegar-desde-ssm.sh — EN la EC2, en el directorio de un entorno (módulos 86, 120, 121 y 122):
#   cd /opt/gastos/staging && ./infra/aws/desplegar-desde-ssm.sh staging
# Lo llaman el CI (por SSM Run Command, tras dejar aquí el paquete) y el arranque de una máquina nueva. Monta los
# .env con la configuración del paquete (infra/entornos/<entorno>.env) y los secretos de SSM, que lee con el rol de
# la máquina, y despliega la versión que trae el paquete (el archivo VERSION).
set -euo pipefail
ENTORNO="${1:?Uso: $0 produccion|staging}"
case "$ENTORNO" in produccion | staging) ;; *) echo "❌ Entorno desconocido: $ENTORNO"; exit 1 ;; esac
cd "$(dirname "$0")/../.."                      # /opt/gastos/<entorno>
REGION="${REGION:-$(curl -fsS -m 2 -H "X-aws-ec2-metadata-token: $(curl -fsS -m 2 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token)" http://169.254.169.254/latest/meta-data/placement/region)}"

# Un .env por servicio (módulo 120): cada contenedor recibe SOLO lo suyo (su env_file en compose.prod.yaml), y su
# certificado de mTLS en tls/<servicio>/ (montado en /run/tls, de solo lectura). De /gastos/<entorno>/<servicio>/:
#   backend      → .env (con la configuración de infra/entornos/<entorno>.env) y tls/backend/
#   maquetador   → .env.maquetador y tls/maquetador/
#   estadisticas → .env.estadisticas y tls/estadisticas/
#   relay        → .env.relay (módulo 121: su contraseña de Kafka; sin certificado propio: usa la CA de tls/backend/)
#   kafka        → .env.kafka (la contraseña del admin, para formatear) y tls/kafka/ (módulo 121)
#   respuestas   → .env.respuestas (módulo 122: la contraseña de RabbitMQ de escuchar_respuestas_maquetador)
#   rabbitmq     → .env.rabbitmq (solo la huella) y tls/rabbitmq/ (módulo 122)
# Y rabbitmq/definitions.json (módulo 122): la topología del paquete (infra/rabbitmq/definitions.json) con el hash de la
# contraseña de cada usuario de RabbitMQ, que se lee de SU servicio (una sola fuente por secreto). El broker la carga al
# arrancar y desplegar.sh la vuelve a importar en cada despliegue (una contraseña cambiada vale sin reiniciarlo).
# Y .env.kafka-admin (módulo 121), para el contenedor que crea usuarios, ACLs y topics: la contraseña del admin y la de
# cada usuario SCRAM, copiadas de los suyos (una sola fuente por secreto: SOPS → SSM del servicio que la usa).
# Los TLS_* (los PEM, de varias líneas) van a archivos; el resto, a su .env. Cada .env lleva además la huella de su
# certificado (TLS_HUELLA): si el certificado cambia (una rotación), cambia el .env y `docker compose up -d` recrea esos
# contenedores, que lo leen al arrancar. Permisos: tls/ 0700 (en la máquina solo llega este usuario); dentro, 0755 y
# 0644, para que el usuario de cada contenedor (otro uid) lea el suyo.
umask 077
python3 - "$ENTORNO" "$REGION" <<'PY'
import hashlib, json, os, subprocess, sys
from pathlib import Path

entorno, region = sys.argv[1:]
# servicio → (su .env, ¿tiene certificado propio?)
SERVICIOS = {
    "backend": (".env", True),
    "maquetador": (".env.maquetador", True),
    "estadisticas": (".env.estadisticas", True),
    "relay": (".env.relay", False),
    "kafka": (".env.kafka", True),
    "respuestas": (".env.respuestas", False),
    "rabbitmq": (".env.rabbitmq", True),
}
# Los usuarios SCRAM de cada servicio (infra/kafka/aprovisionar.py). KAFKA_USUARIO, en SSM si se ha rotado (ejercicio
# 2: el usuario y su pareja -b se turnan); si no, el de siempre
USUARIOS_KAFKA = {"relay": "gastos-relay", "estadisticas": "estadisticas"}
leidos = {}
ARCHIVOS = {"TLS_CA": "ca.crt", "TLS_CERTIFICADO": "tls.crt", "TLS_CLAVE": "tls.key"}
tls = Path("tls")
tls.mkdir(mode=0o700, exist_ok=True)
os.chmod(tls, 0o700)
for servicio, (env, con_tls) in SERVICIOS.items():
    salida = subprocess.run(
        ["aws", "ssm", "get-parameters-by-path", "--region", region, "--path", f"/gastos/{entorno}/{servicio}/",
         "--with-decryption", "--output", "json"],
        check=True, capture_output=True, text=True,
    )
    parametros = {p["Name"].rsplit("/", 1)[1]: p["Value"] for p in json.loads(salida.stdout)["Parameters"]}
    # Antes de escribir nada: un entorno que viene del 86 tiene los secretos de Django en /gastos/<entorno>/CLAVE, y
    # aquí solo estarían los TLS_*. Sin esto, el .env se reescribiría sin DJANGO_SECRET_KEY ni GHCR_TOKEN
    if servicio == "backend" and "DJANGO_SECRET_KEY" not in parametros:
        sys.exit(f"❌ /gastos/{entorno}/backend/ no tiene DJANGO_SECRET_KEY: infra/aws/subir-secretos.sh {entorno} "
                 "(desde el módulo 120, los secretos van por servicio). El .env no se ha tocado")
    if servicio in USUARIOS_KAFKA:
        parametros.setdefault("KAFKA_USUARIO", USUARIOS_KAFKA[servicio])
    leidos[servicio] = dict(parametros)
    parametros.pop("KAFKA_CONTRASENA_ANTERIOR", None)  # solo para kafka-admin: el servicio no la necesita
    lineas = []
    if servicio == "backend":
        lineas += [Path(f"infra/entornos/{entorno}.env").read_text(), "", f"# ── Secretos: de SSM (/gastos/{entorno}/backend/), al desplegar ──"]
    if not con_tls:
        lineas += [f"{k}={v}" for k, v in sorted(parametros.items())]
        Path(f"{env}.nuevo").write_text("\n".join(lineas) + "\n")
        os.replace(f"{env}.nuevo", env)
        continue
    d = tls / servicio
    d.mkdir(exist_ok=True)
    os.chmod(d, 0o755)
    huella = hashlib.sha256()
    for clave, archivo in ARCHIVOS.items():
        if clave not in parametros:
            sys.exit(f"❌ Falta /gastos/{entorno}/{servicio}/{clave}: infra/aws/subir-certificados.sh {entorno}")
        valor = parametros.pop(clave)
        huella.update(valor.encode())
        nuevo = d / f".{archivo}.nuevo"
        nuevo.write_text(valor)
        os.chmod(nuevo, 0o644)
        nuevo.replace(d / archivo)
    lineas += [f"{k}={v}" for k, v in sorted(parametros.items())]
    lineas.append(f"TLS_HUELLA={huella.hexdigest()[:16]}")  # no es un secreto: cambia cuando cambia el certificado
    Path(f"{env}.nuevo").write_text("\n".join(lineas) + "\n")
    os.replace(f"{env}.nuevo", env)
# El .env de kafka-admin: la del admin y la de cada usuario SCRAM (KAFKA_CONTRASENA_<USUARIO>, como las espera
# aprovisionar.py). Durante una rotación (ejercicio 2), también la del usuario anterior, el de la pareja
def variable(usuario):
    return "KAFKA_CONTRASENA_" + usuario.upper().replace("-", "_")


def pareja(usuario):
    return usuario.removesuffix("-b") if usuario.endswith("-b") else f"{usuario}-b"


if not leidos["kafka"].get("ADMIN_CONTRASENA"):
    sys.exit(f"❌ Falta /gastos/{entorno}/kafka/ADMIN_CONTRASENA (infra/secretos/{entorno}.env: subir-secretos.sh)")
lineas = ["KAFKA_ADMIN_USUARIO=admin", f"KAFKA_ADMIN_CONTRASENA={leidos['kafka']['ADMIN_CONTRASENA']}"]
for servicio in USUARIOS_KAFKA:
    p = leidos[servicio]
    if not p.get("KAFKA_CONTRASENA"):
        sys.exit(f"❌ Falta /gastos/{entorno}/{servicio}/KAFKA_CONTRASENA (infra/secretos/{entorno}.env: subir-secretos.sh)")
    lineas.append(f"{variable(p['KAFKA_USUARIO'])}={p['KAFKA_CONTRASENA']}")
    if p.get("KAFKA_CONTRASENA_ANTERIOR"):
        lineas.append(f"{variable(pareja(p['KAFKA_USUARIO']))}={p['KAFKA_CONTRASENA_ANTERIOR']}")
Path(".env.kafka-admin.nuevo").write_text("\n".join(lineas) + "\n")
os.replace(".env.kafka-admin.nuevo", ".env.kafka-admin")

# Módulo 122: las definiciones de RabbitMQ con los hashes. Cada contraseña, de la variable de su servicio
CONTRASENAS_RABBITMQ = {
    "gastos-celery": ("backend", "CELERY_RABBITMQ_CONTRASENA"),
    "gastos-comandos": ("relay", "RABBITMQ_COMANDOS_CONTRASENA"),
    "gastos-respuestas": ("respuestas", "RABBITMQ_RESPUESTAS_CONTRASENA"),
    "maquetador": ("maquetador", "MAQUETADOR_RABBITMQ_CONTRASENA"),
}
entorno_rabbitmq = {"PATH": os.environ["PATH"]}
for usuario, (servicio, clave) in CONTRASENAS_RABBITMQ.items():
    if not leidos[servicio].get(clave):
        sys.exit(f"❌ Falta /gastos/{entorno}/{servicio}/{clave} (infra/secretos/{entorno}.env: subir-secretos.sh)")
    entorno_rabbitmq["RABBITMQ_CONTRASENA_" + usuario.upper().replace("-", "_")] = leidos[servicio][clave]
Path("rabbitmq").mkdir(mode=0o700, exist_ok=True)
os.chmod("rabbitmq", 0o700)
subprocess.run(  # las contraseñas por el entorno del proceso, no por argv (se verían en ps)
    [sys.executable, "infra/rabbitmq/definiciones.py", "generar", "--salida", "rabbitmq/definitions.json",
     *[f"--exigir={u}" for u in CONTRASENAS_RABBITMQ]],
    env=entorno_rabbitmq, check=True, stdout=subprocess.DEVNULL,
)
PY
# Las imágenes son privadas: un token de GitHub de SOLO lectura (read:packages), de SSM como los demás. La máquina
# es nueva a menudo: el login no puede ser un paso a mano
TOKEN=$(grep -E '^GHCR_TOKEN=' .env | tail -n 1 | cut -d= -f2- || true)
if [[ -n $TOKEN ]]; then
  printf '%s' "$TOKEN" | docker login ghcr.io -u "$(grep -E '^GHCR_OWNER=' .env | cut -d= -f2 | cut -d' ' -f1)" --password-stdin >/dev/null
fi
VERSION=$(cat VERSION) ./infra/desplegar.sh
