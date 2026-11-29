#!/usr/bin/env bash
# infra/aws/desplegar-por-ssm.sh — desde GitHub Actions, con las credenciales del rol OIDC (módulo 86):
#   infra/aws/desplegar-por-ssm.sh staging sha-1a2b3c4
#   infra/aws/desplegar-por-ssm.sh produccion v1.4.0
# Sin SSH: deja el paquete (sin secretos) en S3 y pide a la EC2, con SSM Run Command, que lo despliegue. La máquina
# lee los secretos de SSM con su propio rol. Luego, la Lambda de los tickets, a la imagen de ese mismo commit.
# Variables: AWS_REGION, BUCKET (el de despliegues), ECR_LAMBDA (la URL del repositorio), IMAGEN_LAMBDA (sha-…).
set -euo pipefail
ENTORNO="${1:?Uso: $0 produccion|staging VERSION}"
VERSION="${2:?Uso: $0 produccion|staging VERSION}"
case "$ENTORNO" in produccion | staging) ;; *) echo "::error::Entorno desconocido: $ENTORNO"; exit 1 ;; esac
# La versión acaba en una orden que interpreta el shell de la máquina: solo con el formato esperado
[[ $VERSION =~ ^(v[0-9]+\.[0-9]+\.[0-9]+|sha-[0-9a-f]{7})$ ]] || { echo "::error::Versión no válida: $VERSION"; exit 1; }
[[ ${IMAGEN_LAMBDA:-} =~ ^sha-[0-9a-f]{7}$ ]] || { echo "::error::IMAGEN_LAMBDA no válida: ${IMAGEN_LAMBDA:-}"; exit 1; }
: "${AWS_REGION:?}" "${BUCKET:?}" "${ECR_LAMBDA:?}"

# ── 1. El paquete: lo que necesita el entorno en la máquina (sin un solo secreto) ──
paquete=$(mktemp)
trap 'rm -f "$paquete"' EXIT
printf '%s\n' "$VERSION" > VERSION
# staging-desde-produccion.sh es del ejercicio 2 del módulo 86: va en el paquete solo si lo tienes
opcionales=()
[[ -f infra/staging-desde-produccion.sh ]] && opcionales+=(infra/staging-desde-produccion.sh)
tar -cf "$paquete" VERSION compose.prod.yaml compose.edge.yaml infra/Caddyfile infra/desplegar.sh \
  infra/aws/desplegar-desde-ssm.sh infra/aws/bloquear-imds.sh infra/observabilidad/otelcol.prod.yaml \
  infra/kafka/broker.env infra/kafka/arrancar.sh infra/kafka/aprovisionar.py infra/kafka/cuotas.sh \
  infra/rabbitmq/rabbitmq.conf infra/rabbitmq/plugins infra/rabbitmq/definitions.json infra/rabbitmq/definiciones.py \
  "infra/entornos/$ENTORNO.env" "${opcionales[@]}"
rm VERSION
aws s3 cp "$paquete" "s3://$BUCKET/$ENTORNO/paquetes/$VERSION.tar" --region "$AWS_REGION" --only-show-errors

# ── 2. ¿Está encendida? ──
INSTANCIA=$(aws ec2 describe-instances --region "$AWS_REGION" \
  --filters Name=tag:Name,Values=gastos Name=instance-state-name,Values=running \
  --query 'Reservations[].Instances[].InstanceId' --output text)
if [[ -z $INSTANCIA ]]; then
  # Apagada: la siguiente que se cree levantará ESTA versión (arranque.sh lee actual.tar)
  aws s3 cp "$paquete" "s3://$BUCKET/$ENTORNO/actual.tar" --region "$AWS_REGION" --only-show-errors
  echo "::notice::La máquina está apagada (encendida = false): $VERSION se levantará al encenderla"
else
  # ── 3. Run Command: como el usuario ubuntu, en el directorio del entorno ──
  orden="cd /opt/gastos/$ENTORNO && aws s3 cp s3://$BUCKET/$ENTORNO/paquetes/$VERSION.tar - --region $AWS_REGION | tar -xf - && ./infra/aws/desplegar-desde-ssm.sh $ENTORNO"
  parametros=$(python3 -c 'import json,sys; print(json.dumps({"commands": ["sudo -u ubuntu -i bash -c " + json.dumps(sys.argv[1])], "executionTimeout": ["1200"]}))' "$orden")
  ID=$(aws ssm send-command --region "$AWS_REGION" --instance-ids "$INSTANCIA" --document-name AWS-RunShellScript \
    --comment "gastos $ENTORNO $VERSION" --parameters "$parametros" --query Command.CommandId --output text)
  echo "▶ $ENTORNO $VERSION en $INSTANCIA (comando $ID)"
  for _ in $(seq 1 120); do # hasta 20 min (el waiter del CLI se rinde a los 100 s)
    ESTADO=$(aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$ID" --instance-id "$INSTANCIA" \
      --query Status --output text 2>/dev/null || echo Pending)
    [[ $ESTADO == Pending || $ESTADO == InProgress || $ESTADO == Delayed ]] || break
    sleep 10
  done
  aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$ID" --instance-id "$INSTANCIA" \
    --query '[StandardOutputContent,StandardErrorContent]' --output text
  [[ $ESTADO == Success ]] || { echo "::error::El despliegue terminó en $ESTADO"; exit 1; }
  aws s3 cp "$paquete" "s3://$BUCKET/$ENTORNO/actual.tar" --region "$AWS_REGION" --only-show-errors
fi

# ── 4. La Lambda de los tickets (módulo 86b), a la imagen de este commit ──
FUNCION="gastos-tickets-$ENTORNO"
if aws lambda get-function --region "$AWS_REGION" --function-name "$FUNCION" >/dev/null 2>&1; then
  aws lambda update-function-code --region "$AWS_REGION" --function-name "$FUNCION" \
    --image-uri "$ECR_LAMBDA:$IMAGEN_LAMBDA" --query LastUpdateStatus --output text
  aws lambda wait function-updated-v2 --region "$AWS_REGION" --function-name "$FUNCION"
else
  echo "::notice::$FUNCION aún no existe: lambda_imagen_tag = \"$IMAGEN_LAMBDA\" en terraform.tfvars y apply"
fi
echo "✅ $ENTORNO: $VERSION"
