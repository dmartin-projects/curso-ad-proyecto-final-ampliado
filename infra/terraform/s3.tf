# infra/terraform/s3.tf — los archivos de los hogares y los paquetes de despliegue (módulos 68 y 86)
resource "aws_s3_bucket" "archivos" {
  for_each = local.entornos
  bucket   = "gastos-archivos-${each.key}-${local.cuenta}" # los nombres son globales: con el ID de la cuenta
  lifecycle {
    prevent_destroy = true # aquí están los tickets, los extractos y los documentos de los hogares
  }
}

resource "aws_s3_bucket" "despliegues" {
  bucket        = "gastos-despliegues-${local.cuenta}"
  force_destroy = true # paquetes que el CI vuelve a generar: nada que conservar
}

# Todo privado: los tickets y los extractos se descargan con URLs firmadas que caducan en 5 minutos
resource "aws_s3_bucket_public_access_block" "todos" {
  for_each                = merge({ for e, b in aws_s3_bucket.archivos : e => b.id }, { despliegues = aws_s3_bucket.despliegues.id })
  bucket                  = each.value
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "archivos" {
  for_each = aws_s3_bucket.archivos
  bucket   = each.value.id
  versioning_configuration {
    status = "Enabled" # un borrado o una sobrescritura por error se deshacen (30 días: abajo)
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "archivos" {
  for_each = aws_s3_bucket.archivos
  bucket   = each.value.id
  rule {
    id     = "versiones-antiguas"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30 # y no para siempre: el derecho de supresión (módulo 107) también llega aquí
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "despliegues" {
  bucket = aws_s3_bucket.despliegues.id
  dynamic "rule" {
    for_each = local.entornos
    content {
      id     = "paquetes-viejos-${rule.value}"
      status = "Enabled"
      filter {
        prefix = "${rule.value}/paquetes/" # <entorno>/actual.tar no caduca: es lo que levanta una máquina nueva
      }
      expiration {
        days = 30
      }
    }
  }
}
