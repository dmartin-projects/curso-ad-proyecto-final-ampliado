#!/usr/bin/env bash
# infra/aws/desplegar-desde-ssm.sh — EN la EC2, en el directorio de un entorno (módulo 86):
#   cd /opt/gastos/staging && ./infra/aws/desplegar-desde-ssm.sh staging
# Lo llaman el CI (por SSM Run Command, tras dejar aquí el paquete) y el arranque de una máquina nueva. Monta el
# .env con la configuración del paquete (infra/entornos/<entorno>.env) y los secretos de SSM, que lee con el rol de
# la máquina, y despliega la versión que trae el paquete (el archivo VERSION).
set -euo pipefail
ENTORNO="${1:?Uso: $0 produccion|staging}"
case "$ENTORNO" in produccion | staging) ;; *) echo "❌ Entorno desconocido: $ENTORNO"; exit 1 ;; esac
cd "$(dirname "$0")/../.."                      # /opt/gastos/<entorno>
REGION="${REGION:-$(curl -fsS -m 2 -H "X-aws-ec2-metadata-token: $(curl -fsS -m 2 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token)" http://169.254.169.254/latest/meta-data/placement/region)}"

umask 077
{
  cat "infra/entornos/$ENTORNO.env"
  echo
  echo "# ── Secretos: de SSM (/gastos/$ENTORNO/), al desplegar ──"
  aws ssm get-parameters-by-path --region "$REGION" --path "/gastos/$ENTORNO/" --with-decryption --recursive \
    --query 'Parameters[].[Name,Value]' --output text \
    | while IFS=$'\t' read -r nombre valor; do printf '%s=%s\n' "${nombre##*/}" "$valor"; done
} > .env.nuevo
mv .env.nuevo .env
# Las imágenes son privadas: un token de GitHub de SOLO lectura (read:packages), de SSM como los demás. La máquina
# es nueva a menudo: el login no puede ser un paso a mano
TOKEN=$(grep -E '^GHCR_TOKEN=' .env | tail -n 1 | cut -d= -f2- || true)
if [[ -n $TOKEN ]]; then
  printf '%s' "$TOKEN" | docker login ghcr.io -u "$(grep -E '^GHCR_OWNER=' .env | cut -d= -f2 | cut -d' ' -f1)" --password-stdin >/dev/null
fi
VERSION=$(cat VERSION) ./infra/desplegar.sh
