#!/usr/bin/env bash
# infra/aws/crear-aurora.sh — el clúster de Aurora PostgreSQL, con express configuration (módulo 86). Idempotente.
#
# Por qué un script y no Terraform: en el Free Plan Aurora solo existe con express configuration, y el provider de
# AWS aún no la tiene (hashicorp/terraform-provider-aws#47117). Terraform lo lee (data "aws_rds_cluster").
# Express configuration = sin VPC, con internet access gateway y SOLO autenticación IAM: no hay contraseña que
# filtrar, y se entra con un token de 15 minutos firmado con tus credenciales (o el rol de la EC2).
#   AWS_PROFILE=gastos infra/aws/crear-aurora.sh
set -euo pipefail
REGION="${REGION:-eu-west-1}"
CLUSTER="${CLUSTER:-gastos}"

if ! aws rds describe-db-clusters --region "$REGION" --db-cluster-identifier "$CLUSTER" >/dev/null 2>&1; then
  echo "▶ Creando $CLUSTER (unos segundos: express configuration)…"
  aws rds create-db-cluster --region "$REGION" --db-cluster-identifier "$CLUSTER" \
    --engine aurora-postgresql --with-express-configuration >/dev/null
fi
aws rds wait db-cluster-available --region "$REGION" --db-cluster-identifier "$CLUSTER"

# Scale-to-zero: 0 ACU en reposo (solo se paga el almacenamiento) y se pausa a los 5 minutos sin conexiones.
# Máximo 4: el tope del Free Plan. Copias continuas de 7 días (PITR): volver a cualquier segundo de esa semana
echo "▶ Capacidad 0-4 ACU, pausa a los 300 s, copias de 7 días"
aws rds modify-db-cluster --region "$REGION" --db-cluster-identifier "$CLUSTER" --apply-immediately \
  --serverless-v2-scaling-configuration MinCapacity=0,MaxCapacity=4,SecondsUntilAutoPause=300 \
  --backup-retention-period 7 --deletion-protection >/dev/null
aws rds wait db-cluster-available --region "$REGION" --db-cluster-identifier "$CLUSTER"
aws rds describe-db-clusters --region "$REGION" --db-cluster-identifier "$CLUSTER" \
  --query 'DBClusters[0].{endpoint:Endpoint,motor:EngineVersion,capacidad:ServerlessV2ScalingConfiguration,copias:BackupRetentionPeriod}'
echo "✅ Siguiente: infra/aws/preparar-aurora.sh (bases de datos y usuarios)"
