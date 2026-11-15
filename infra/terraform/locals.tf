# infra/terraform/locals.tf — nombres que se repiten (módulo 86)
data "aws_caller_identity" "yo" {}

locals {
  cuenta   = data.aws_caller_identity.yo.account_id
  entornos = toset(["produccion", "staging"])
  # El sufijo de cada entorno en los nombres de PostgreSQL: los roles son del clúster entero, y staging y producción
  # comparten clúster (cada uno con su base de datos)
  sufijo_bd = { produccion = "", staging = "_staging" }
  # Los usuarios de la base de datos que puede usar la EC2 (rds-db:connect). Sin contraseña: token de IAM
  usuarios_bd = flatten([for e in local.entornos : [
    "gastos${local.sufijo_bd[e]}", "gastos${local.sufijo_bd[e]}_asistente_sql", "estadisticas${local.sufijo_bd[e]}",
  ]])
}
