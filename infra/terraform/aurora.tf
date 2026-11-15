# infra/terraform/aurora.tf — Aurora PostgreSQL Serverless v2 (módulo 86), solo para LEERLA
#
# En una cuenta del Free Plan, Aurora solo existe con "express configuration" (máx. 4 ACU y 1 GB por clúster, sin
# VPC, internet access gateway y solo autenticación IAM), y el provider de AWS todavía no sabe crearla así (issue
# hashicorp/terraform-provider-aws#47117). La crea y la ajusta infra/aws/crear-aurora.sh (scale-to-zero: 0-4 ACU,
# pausa a los 5 min); las bases de datos y los usuarios, infra/aws/preparar-aurora.sh. Terraform solo necesita
# saber dónde está: el endpoint (para los .env) y su resource id (para los permisos rds-db:connect).
data "aws_rds_cluster" "gastos" {
  cluster_identifier = var.aurora_cluster
}
