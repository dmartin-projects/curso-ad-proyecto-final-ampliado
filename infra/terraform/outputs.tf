# infra/terraform/outputs.tf (módulo 86)
output "ip" {
  description = "La Elastic IP (registros A de api.gastos y api.staging.gastos): no cambia aunque la máquina sí"
  value       = aws_eip.gastos.public_ip
}

output "consola" {
  description = "Entrar en la máquina, sin SSH (plugin de Session Manager del AWS CLI)"
  value       = var.encendida ? "aws ssm start-session --region ${var.region} --target ${aws_instance.gastos[0].id}" : "apagada (encendida = false)"
}

output "aurora_endpoint" {
  description = "Para DATABASE_URL en infra/entornos/*.env"
  value       = data.aws_rds_cluster.gastos.endpoint
}

output "colas_tickets" {
  description = "Para TICKETS_SQS_URL en infra/entornos/*.env"
  value       = { for e, c in aws_sqs_queue.tickets : e => c.url }
}

output "buckets_archivos" {
  description = "Para S3_BUCKET en infra/entornos/*.env"
  value       = { for e, b in aws_s3_bucket.archivos : e => b.bucket }
}

output "github" {
  description = "Para GitHub (variables del repo): AWS_ROL_DESPLIEGUE, AWS_BUCKET_DESPLIEGUES, AWS_ECR_LAMBDA"
  value = {
    AWS_ROL_DESPLIEGUE     = aws_iam_role.despliegue.arn
    AWS_BUCKET_DESPLIEGUES = aws_s3_bucket.despliegues.bucket
    AWS_ECR_LAMBDA         = aws_ecr_repository.lambda.repository_url
  }
}

output "vercel_project_id" {
  description = "Para GitHub: variable VERCEL_PROJECT_ID"
  value       = vercel_project.gastos.id
}

output "vercel_team_id" {
  description = "Para GitHub: variable VERCEL_ORG_ID"
  value       = vercel_project.gastos.team_id
}

output "urls" {
  value = {
    produccion = "https://gastos.${var.dominio}  →  https://api.gastos.${var.dominio}"
    staging    = "https://staging.gastos.${var.dominio}  →  https://api.staging.gastos.${var.dominio}"
  }
}

output "vercel_bypass" {
  description = "Para GitHub (environment staging): secreto VERCEL_AUTOMATION_BYPASS_SECRET"
  value       = vercel_project_protection_bypass.humo.secret
  sensitive   = true
}
