# infra/terraform/versions.tf — Terraform y sus providers (módulo 86)
terraform {
  required_version = ">= 1.11" # 1.10: ephemeral; 1.11: atributos write-only

  required_providers {
    aws       = { source = "hashicorp/aws", version = "~> 6.73" }
    archive   = { source = "hashicorp/archive", version = "~> 2.7" } # módulo 86c: el zip de las Lambdas de costes
    vercel    = { source = "vercel/vercel", version = "~> 5.24" }
    hostinger = { source = "hostinger/hostinger", version = "~> 0.1.7" } # 0.x: versión fija, revisa antes de subir
  }

  # El estado, en S3 con bloqueo NATIVO (use_lockfile, Terraform 1.10+): dos "apply" a la vez no se pisan, y ya no
  # hace falta la tabla de DynamoDB de antes. Configuración parcial: bucket y región en estado.s3.hcl
  # (terraform init -backend-config=estado.s3.hcl). El bucket lo crea infra/aws/crear-estado.sh, una vez.
  backend "s3" {
    key          = "gastos/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region # las credenciales: las de tu usuario (aws configure sso) o, en GitHub, las del rol OIDC
  default_tags {
    tags = { proyecto = "gastos", gestionado = "terraform" } # para filtrar en la factura y en el monitor de costes
  }
}

# Módulo 86c: la métrica de la factura (EstimatedCharges) solo existe en us-east-1
provider "aws" {
  alias  = "virginia"
  region = "us-east-1"
  default_tags {
    tags = { proyecto = "gastos", gestionado = "terraform" }
  }
}

provider "vercel" {
  team = var.vercel_equipo # el token, en VERCEL_API_TOKEN
}

provider "hostinger" {} # el token, en HOSTINGER_API_TOKEN (hPanel → API)
