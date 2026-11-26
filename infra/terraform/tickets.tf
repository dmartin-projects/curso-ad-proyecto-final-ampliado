# infra/terraform/tickets.tf — la lectura de tickets en una Lambda detrás de SQS (módulo 86b), una por entorno
#
#   web (Django) ──SendMessage {"ticket_id"}──▶ cola ──lote──▶ Lambda (OCR + IA) ──HTTP firmado──▶ API
#                                                │ 3 entregas fallidas
#                                                ▼
#                                               DLQ ──alarma──▶ SNS (email)

locals {
  # El LOTE entero (hasta 5 tickets seguidos, unos 10 s cada uno). Cada ticket empieza solo si quedan IA_TIMEOUT + 15 s
  # (handler.py): si no, vuelve a la cola sin leerse, en vez de que un timeout devuelva también los ya leídos
  lambda_segundos = 120
  ventana_lote    = 5 # maximum_batching_window_in_seconds del event source mapping
}

resource "aws_sqs_queue" "tickets_dlq" {
  for_each                  = local.entornos
  name                      = "gastos-tickets-dlq-${each.key}"
  message_retention_seconds = 14 * 24 * 3600 # el máximo: tiempo para mirar qué pasó y devolverlos a la cola
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "tickets" {
  for_each = local.entornos
  name     = "gastos-tickets-${each.key}"
  # 6 × el timeout de la Lambda + la ventana del lote (lo que recomienda AWS): si no, un mensaje que aún se está
  # leyendo se vuelve visible y lo coge otra instancia (dos lecturas a la vez del mismo ticket). Es también lo que
  # tarda en volver un mensaje fallido: unos 12 minutos
  visibility_timeout_seconds = 6 * local.lambda_segundos + local.ventana_lote
  receive_wait_time_seconds  = 20 # long polling: menos peticiones vacías (cada una cuenta para el gratuito)
  message_retention_seconds  = 4 * 24 * 3600
  sqs_managed_sse_enabled    = true # cifrado en reposo, gestionado por SQS (sin coste ni clave que administrar)
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tickets_dlq[each.key].arn
    # Tres entregas fallidas (una cada ~12 min) → DLQ y su alarma, a los ~36 min. El ticket sigue en "procesando":
    # lo reencola después el barrido de beat (módulo 74), que espera a que lleve una hora quieto
    maxReceiveCount = 3
  })
}

resource "aws_sqs_queue_redrive_allow_policy" "tickets_dlq" {
  for_each  = local.entornos
  queue_url = aws_sqs_queue.tickets_dlq[each.key].id
  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns   = [aws_sqs_queue.tickets[each.key].arn]
  })
}

# La imagen de la Lambda (docker build --target lambda): ECR, porque Lambda no lee de GHCR
resource "aws_ecr_repository" "lambda" {
  name                 = "gastos-lambda-tickets"
  image_tag_mutability = "IMMUTABLE" # sha-1a2b3c4 es siempre la misma imagen
  force_delete         = true
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "lambda" {
  repository = aws_ecr_repository.lambda.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Las 10 últimas: 500 MB gratis al mes en ECR"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }
      action       = { type = "expire" }
    }]
  })
}

# Lambda descarga la imagen con el permiso del repositorio (no con el de su rol)
data "aws_iam_policy_document" "ecr_lambda" {
  statement {
    actions = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    condition {
      test     = "StringLike"
      variable = "aws:sourceArn"
      values   = ["arn:aws:lambda:${var.region}:${local.cuenta}:function:gastos-tickets-*"]
    }
  }
}

resource "aws_ecr_repository_policy" "lambda" {
  repository = aws_ecr_repository.lambda.name
  policy     = data.aws_iam_policy_document.ecr_lambda.json
}

resource "aws_cloudwatch_log_group" "tickets" {
  for_each          = local.entornos
  name              = "/aws/lambda/gastos-tickets-${each.key}"
  retention_in_days = 14 # sin esto, para siempre (y se paga por GB guardado)
}

data "aws_iam_policy_document" "lambda_asume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "tickets" {
  for_each           = local.entornos
  name               = "gastos-lambda-tickets-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.lambda_asume.json
}

# Nada de la base de datos ni de S3: lo que la Lambda necesita se lo da la API (y el archivo, una URL firmada)
data "aws_iam_policy_document" "tickets" {
  for_each = local.entornos
  statement {
    sid       = "SusLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.tickets[each.key].arn}:*"]
  }
  statement {
    sid       = "SuCola"
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"]
    resources = [aws_sqs_queue.tickets[each.key].arn]
  }
  statement {
    sid     = "SusDosSecretos"
    actions = ["ssm:GetParameters"]
    # Módulo 120: los secretos van por servicio (/gastos/<entorno>/<servicio>/); estos dos son los de Django (backend)
    resources = [for n in ["IA_API_KEY", "TICKETS_LAMBDA_SECRETO"] :
    "arn:aws:ssm:${var.region}:${local.cuenta}:parameter/gastos/${each.key}/backend/${n}"]
  }
}

resource "aws_iam_role_policy" "tickets" {
  for_each = local.entornos
  name     = "gastos-lambda-tickets-${each.key}"
  role     = aws_iam_role.tickets[each.key].id
  policy   = data.aws_iam_policy_document.tickets[each.key].json
}

resource "aws_lambda_function" "tickets" {
  for_each      = var.lambda_imagen_tag == "" ? toset([]) : local.entornos
  function_name = "gastos-tickets-${each.key}"
  role          = aws_iam_role.tickets[each.key].arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.lambda.repository_url}:${var.lambda_imagen_tag}"
  architectures = ["x86_64"]
  memory_size   = 2048 # Tesseract con una foto de 12 MP; y más memoria = más CPU (Lambda las da juntas)
  timeout       = local.lambda_segundos
  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.tickets[each.key].name
  }
  environment {
    variables = {
      TICKETS_API_URL = "https://api.${each.key == "staging" ? "staging." : ""}gastos.${var.dominio}"
      SSM_PREFIJO     = "/gastos/${each.key}/backend" # los secretos, de SSM al arrancar: no en estas variables
    }
  }
  lifecycle {
    ignore_changes = [image_uri] # la cambia el CI en cada despliegue (update-function-code)
  }
}

resource "aws_lambda_event_source_mapping" "tickets" {
  for_each                           = aws_lambda_function.tickets
  event_source_arn                   = aws_sqs_queue.tickets[each.key].arn
  function_name                      = each.value.arn
  batch_size                         = 5
  maximum_batching_window_in_seconds = local.ventana_lote
  function_response_types            = ["ReportBatchItemFailures"] # partial batch response: el handler lo usa
  scaling_config {
    # Como mucho 2 a la vez: no saturar la cuota de la IA. Mejor que la concurrencia reservada, que una cuenta
    # nueva (límite de 10) ni siquiera puede reservar
    maximum_concurrency = 2
  }
}

# ── Avisos ──
resource "aws_sns_topic" "alertas" {
  name = "gastos-alertas"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alertas.arn
  protocol  = "email"
  endpoint  = var.alertas_email # llega un correo para confirmar: hasta entonces, no avisa
}

resource "aws_cloudwatch_metric_alarm" "dlq" {
  for_each            = local.entornos
  alarm_name          = "gastos-tickets-dlq-${each.key}"
  alarm_description   = "Hay tickets que la Lambda no pudo leer tras 3 intentos (cola ${aws_sqs_queue.tickets_dlq[each.key].name})"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.tickets_dlq[each.key].name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]
  ok_actions          = [aws_sns_topic.alertas.arn]
}
