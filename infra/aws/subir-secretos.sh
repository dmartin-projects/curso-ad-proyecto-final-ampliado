#!/usr/bin/env bash
# infra/aws/subir-secretos.sh — los secretos de un entorno, de SOPS a SSM Parameter Store (módulo 86).
#
# SOPS sigue siendo la FUENTE (cifrada y versionada en el repositorio, con su historial y sus revisiones); SSM es
# donde los LEEN la EC2 y la Lambda, con su rol de IAM. Ni GitHub ni la máquina tienen la clave de age.
# Cada línea CLAVE=valor → /gastos/<entorno>/CLAVE (SecureString, cifrado con la clave aws/ssm; nivel estándar,
# gratis). Los valores no se imprimen ni pasan por la línea de órdenes: van por la entrada estándar, en JSON.
#   AWS_PROFILE=gastos infra/aws/subir-secretos.sh staging
set -euo pipefail
ENTORNO="${1:?Uso: $0 produccion|staging}"
case "$ENTORNO" in produccion | staging) ;; *) echo "❌ Entorno desconocido: $ENTORNO"; exit 1 ;; esac
REGION="${REGION:-eu-west-1}"
cd "$(dirname "$0")/../.."

n=0
while IFS= read -r linea; do
  [[ -z $linea || $linea == \#* ]] && continue
  clave="${linea%%=*}"
  valor="${linea#*=}"
  [[ $clave =~ ^[A-Z][A-Z0-9_]*$ ]] || { echo "❌ Clave no válida: $clave"; exit 1; }
  [[ -z $valor ]] && continue # vacía: ese servicio no se usa en este entorno
  python3 -c 'import json,sys; print(json.dumps({"Name": sys.argv[1], "Value": sys.stdin.read().removesuffix("\n"), "Type": "SecureString", "Overwrite": True}))' \
    "/gastos/$ENTORNO/$clave" <<<"$valor" \
    | aws ssm put-parameter --region "$REGION" --cli-input-json file:///dev/stdin >/dev/null
  n=$((n + 1))
done < <(sops decrypt "infra/secretos/$ENTORNO.env")
echo "✅ $n secretos de $ENTORNO en /gastos/$ENTORNO/ (los valores no se han mostrado)"
