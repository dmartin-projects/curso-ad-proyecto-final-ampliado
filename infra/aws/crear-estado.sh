#!/usr/bin/env bash
# infra/aws/crear-estado.sh — el bucket del estado de Terraform, UNA vez y desde tu ordenador (módulo 86).
# El estado no puede guardarse en algo que el propio Terraform crea: este bucket va aparte. Privado, cifrado y
# con versionado (un estado roto se recupera de la versión anterior). El bloqueo lo hace Terraform (use_lockfile).
#   AWS_PROFILE=gastos infra/aws/crear-estado.sh
set -euo pipefail
REGION="${REGION:-eu-west-1}"
CUENTA=$(aws sts get-caller-identity --query Account --output text)
BUCKET="gastos-tfstate-$CUENTA"
if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "Ya existe: $BUCKET"
else
  aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" --create-bucket-configuration "LocationConstraint=$REGION"
fi
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
printf 'bucket = "%s"\nregion = "%s"\n' "$BUCKET" "$REGION" > "$(dirname "$0")/../terraform/estado.s3.hcl"
echo "✅ $BUCKET listo. Ahora: cd infra/terraform && terraform init -backend-config=estado.s3.hcl"
