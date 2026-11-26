#!/usr/bin/env bash
# infra/aws/desplegar-desde-ssm.sh — EN la EC2, en el directorio de un entorno (módulos 86 y 120):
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
# Los TLS_* (los PEM, de varias líneas) van a archivos; el resto, a su .env. Cada .env lleva además la huella de su
# certificado (TLS_HUELLA): si el certificado cambia (una rotación), cambia el .env y `docker compose up -d` recrea esos
# contenedores, que lo leen al arrancar. Permisos: tls/ 0700 (en la máquina solo llega este usuario); dentro, 0755 y
# 0644, para que el usuario de cada contenedor (otro uid) lea el suyo.
umask 077
python3 - "$ENTORNO" "$REGION" <<'PY'
import hashlib, json, os, subprocess, sys
from pathlib import Path

entorno, region = sys.argv[1:]
SERVICIOS = {"backend": ".env", "maquetador": ".env.maquetador", "estadisticas": ".env.estadisticas"}
ARCHIVOS = {"TLS_CA": "ca.crt", "TLS_CERTIFICADO": "tls.crt", "TLS_CLAVE": "tls.key"}
tls = Path("tls")
tls.mkdir(mode=0o700, exist_ok=True)
os.chmod(tls, 0o700)
for servicio, env in SERVICIOS.items():
    salida = subprocess.run(
        ["aws", "ssm", "get-parameters-by-path", "--region", region, "--path", f"/gastos/{entorno}/{servicio}/",
         "--with-decryption", "--output", "json"],
        check=True, capture_output=True, text=True,
    )
    parametros = {p["Name"].rsplit("/", 1)[1]: p["Value"] for p in json.loads(salida.stdout)["Parameters"]}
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
    lineas = []
    if servicio == "backend":
        lineas += [Path(f"infra/entornos/{entorno}.env").read_text(), "", f"# ── Secretos: de SSM (/gastos/{entorno}/backend/), al desplegar ──"]
    lineas += [f"{k}={v}" for k, v in sorted(parametros.items())]
    lineas.append(f"TLS_HUELLA={huella.hexdigest()[:16]}")  # no es un secreto: cambia cuando cambia el certificado
    Path(f"{env}.nuevo").write_text("\n".join(lineas) + "\n")
    os.replace(f"{env}.nuevo", env)
PY
# Las imágenes son privadas: un token de GitHub de SOLO lectura (read:packages), de SSM como los demás. La máquina
# es nueva a menudo: el login no puede ser un paso a mano
TOKEN=$(grep -E '^GHCR_TOKEN=' .env | tail -n 1 | cut -d= -f2- || true)
if [[ -n $TOKEN ]]; then
  printf '%s' "$TOKEN" | docker login ghcr.io -u "$(grep -E '^GHCR_OWNER=' .env | cut -d= -f2 | cut -d' ' -f1)" --password-stdin >/dev/null
fi
VERSION=$(cat VERSION) ./infra/desplegar.sh
