#!/usr/bin/env bash
# infra/aws/subir-secretos.sh — los secretos de un entorno, de SOPS a SSM Parameter Store (módulos 86, 120, 121 y 122).
#
# SOPS sigue siendo la FUENTE (cifrada y versionada en el repositorio, con su historial y sus revisiones); SSM es
# donde los LEEN la EC2 y la Lambda, con su rol de IAM. Ni GitHub ni la máquina tienen la clave de age.
# Un prefijo por servicio (módulo 120), para que cada contenedor reciba SOLO lo suyo (desplegar-desde-ssm.sh):
#   MAQUETADOR__CLAVE=valor   → /gastos/<entorno>/maquetador/CLAVE
#   ESTADISTICAS__CLAVE=valor → /gastos/<entorno>/estadisticas/CLAVE
#   RELAY__CLAVE=valor        → /gastos/<entorno>/relay/CLAVE      (módulo 121: su contraseña de Kafka)
#   KAFKA__CLAVE=valor        → /gastos/<entorno>/kafka/CLAVE      (módulo 121: la del admin de Kafka)
#   RESPUESTAS__CLAVE=valor   → /gastos/<entorno>/respuestas/CLAVE (módulo 122: escuchar_respuestas_maquetador)
#   CLAVE=valor (sin prefijo) → /gastos/<entorno>/backend/CLAVE   (Django: web, workers, beat… y la Lambda)
# SecureString, cifrado con la clave aws/ssm; nivel estándar, gratis. Los valores no se imprimen ni pasan por la línea
# de órdenes: van por la entrada estándar, en JSON. Los certificados de mTLS no están aquí: subir-certificados.sh.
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
  servicio=backend
  if [[ $clave == *__* ]]; then
    servicio=$(tr '[:upper:]' '[:lower:]' <<<"${clave%%__*}")
    clave="${clave#*__}"
    case "$servicio" in maquetador | estadisticas | relay | kafka | respuestas) ;; *) echo "❌ Servicio desconocido en la clave: $servicio"; exit 1 ;; esac
  fi
  [[ $clave == TLS_* ]] && { echo "❌ $clave: los certificados van con subir-certificados.sh"; exit 1; }
  python3 -c 'import json,sys; print(json.dumps({"Name": sys.argv[1], "Value": sys.stdin.read().removesuffix("\n"), "Type": "SecureString", "Overwrite": True}))' \
    "/gastos/$ENTORNO/$servicio/$clave" <<<"$valor" \
    | aws ssm put-parameter --region "$REGION" --cli-input-json file:///dev/stdin >/dev/null
  n=$((n + 1))
done < <(sops decrypt "infra/secretos/$ENTORNO.env")
echo "✅ $n secretos de $ENTORNO en /gastos/$ENTORNO/<servicio>/ (los valores no se han mostrado)"
