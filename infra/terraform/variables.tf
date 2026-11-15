# infra/terraform/variables.tf (módulo 86). Los valores, en terraform.tfvars (plantilla: terraform.tfvars.example)

# ── AWS ──
variable "region" {
  type    = string
  default = "eu-west-1" # Irlanda
}
variable "encendida" {
  type        = bool
  default     = false
  description = "La EC2 existe (true) o no (false). Al terminar de practicar: false y apply. Aurora se pausa sola."
}
variable "tipo_instancia" {
  type        = string
  default     = "m7i-flex.large" # 2 vCPU, 8 GB: el stack completo. Del Free Plan (se paga con créditos)
  description = "Elegibles en el Free Plan: t3.micro, t3.small, t4g.micro, t4g.small, c7i-flex.large, m7i-flex.large"
}
variable "disco_gb" {
  type    = number
  default = 30 # imágenes de Docker y volúmenes de Redis, RabbitMQ y Kafka (los datos, en Aurora y S3)
}
variable "aurora_cluster" {
  type        = string
  default     = "gastos"
  description = "El identificador del clúster que crea infra/aws/crear-aurora.sh (Terraform aún no sabe crearlo en el Free Plan)"
}
variable "lambda_imagen_tag" {
  type        = string
  default     = ""
  description = "La etiqueta de la imagen de la Lambda en ECR (sha-1a2b3c4). Vacía: sin Lambdas (la primera imagen la sube el CI)"
}
variable "presupuesto_mensual" {
  type        = number
  default     = 30
  description = "Dólares al mes de gasto BRUTO (antes de créditos). Al 50/80 % avisa; al 100 %, avisa y para la EC2"
}
variable "alertas_email" {
  type        = string
  description = "Dónde avisan las alarmas (la DLQ de los tickets) y el monitor de costes. Hay que confirmar la suscripción"
}

# ── Nombres ──
variable "dominio" {
  type        = string
  description = "Tu dominio en Hostinger, p. ej. tudominio.com. Se crean gastos., staging.gastos., api.gastos. y api.staging.gastos."
}
variable "github_repo" {
  type        = string
  description = "usuario/repositorio en GitHub: el rol de despliegue solo se lo da a sus environments, y Vercel asigna staging a su rama main"
}

# ── Vercel ──
variable "vercel_equipo" {
  type        = string
  description = "Slug de tu equipo (scope) de Vercel: el que aparece en sus URLs, p. ej. davids-projects"
}
# Los secretos de Vercel → Caddy: los mismos valores que ORIGEN_SECRETO en infra/secretos/<entorno>.env.
# ephemeral + value_wo: Terraform los envía a Vercel pero NO los guarda ni en el estado ni en el plan.
#   export TF_VAR_origen_secreto_produccion=$(sops decrypt --extract '["ORIGEN_SECRETO"]' ../secretos/produccion.env)
variable "origen_secreto_produccion" {
  type      = string
  sensitive = true
  ephemeral = true
}
variable "origen_secreto_staging" {
  type      = string
  sensitive = true
  ephemeral = true
}
variable "version_secretos" {
  type        = number
  default     = 1
  description = "Súbelo (2, 3…) al rotar los secretos: los atributos write-only no se comparan, solo se reenvían si cambia esto"
}
