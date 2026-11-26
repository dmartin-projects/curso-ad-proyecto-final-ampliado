#!/usr/bin/env bash
# infra/aws/subir-certificados.sh — los certificados de mTLS de un entorno, emitidos y subidos a SSM (módulo 120).
#   AWS_PROFILE=gastos infra/aws/subir-certificados.sh staging      # en TU Mac, con sops, uv y la AWS CLI
#
# 1. Descifra la clave de la CA (infra/secretos/ca-<entorno>.key, SOPS) hacia la entrada estándar de infra/ca/crear.py:
#    la clave no toca el disco, y nunca sale de tu Mac.
# 2. Emite un certificado nuevo (90 días, clave nueva) para cada servicio, en un directorio temporal que se borra al
#    terminar (también si algo falla).
# 3. Sube cada uno a /gastos/<entorno>/<servicio>/TLS_CA, TLS_CERTIFICADO y TLS_CLAVE (SecureString; los valores no se
#    imprimen). desplegar-desde-ssm.sh los escribe en tls/<servicio>/ y reinicia los contenedores cuyo certificado cambió.
# Rotar = esto + desplegar. El certificado de la CA (público) está en el repositorio: infra/ca/<entorno>.crt (durante
# una rotación de la CA, con las dos: la nueva primero, que es la que firma).
set -euo pipefail
ENTORNO="${1:?Uso: $0 produccion|staging}"
case "$ENTORNO" in produccion | staging) ;; *) echo "❌ Entorno desconocido: $ENTORNO"; exit 1 ;; esac
REGION="${REGION:-eu-west-1}"
cd "$(dirname "$0")/../.."
[[ -f "infra/ca/$ENTORNO.crt" ]] || { echo "❌ Falta infra/ca/$ENTORNO.crt (crear.py ca, la primera vez: runbook)"; exit 1; }

dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
sops decrypt --input-type binary --output-type binary "infra/secretos/ca-$ENTORNO.key" \
  | uv run --quiet infra/ca/crear.py emitir --ca-cert "infra/ca/$ENTORNO.crt" --ca-clave - --salida "$dir"

n=0
for servicio in "$dir"/*/; do
  servicio=$(basename "$servicio")
  for par in TLS_CA:ca.crt TLS_CERTIFICADO:tls.crt TLS_CLAVE:tls.key; do
    python3 -c 'import json,sys; print(json.dumps({"Name": sys.argv[1], "Value": open(sys.argv[2]).read(), "Type": "SecureString", "Overwrite": True}))' \
      "/gastos/$ENTORNO/$servicio/${par%%:*}" "$dir/$servicio/${par#*:}" \
      | aws ssm put-parameter --region "$REGION" --cli-input-json file:///dev/stdin >/dev/null
    n=$((n + 1))
  done
done
echo "✅ $n parámetros de TLS en /gastos/$ENTORNO/<servicio>/ (las claves no se han mostrado). Ahora, desplegar"
