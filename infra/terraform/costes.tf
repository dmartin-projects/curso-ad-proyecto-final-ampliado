# infra/terraform/costes.tf — el monitor de costes (módulo 86c)
#
# Con el Free Plan, la factura NETA es 0 mientras quedan créditos: un presupuesto normal (que resta los créditos)
# nunca avisaría. Aquí todo mide el gasto BRUTO, lo que se come los créditos:
#   - AWS Budgets: avisos al 50 % y al 80 % y por previsión; al 100 %, además, para la EC2 (el freno)
#   - Cost Anomaly Detection: un servicio que de pronto gasta más de lo normal (una NAT Gateway olvidada)
#   - una Lambda diaria: lo gastado por servicio y la previsión, por email, a las 8:00 de Madrid
#   - y la alarma de facturación de CloudWatch (us-east-1), sobre la factura estimada (EstimatedCharges): no es el
#     aviso mientras quedan créditos, sino la red para cuando ya se paga (plan de pago, o créditos agotados)

# ── SNS: quién puede publicar en cada tema ──
resource "aws_sns_topic" "presupuesto" {
  name = "gastos-presupuesto-superado" # el 100 %: lo escuchan el email y el freno
}

resource "aws_sns_topic_subscription" "presupuesto_email" {
  topic_arn = aws_sns_topic.presupuesto.arn
  protocol  = "email"
  endpoint  = var.alertas_email
}

# Poner una política a un tema SUSTITUYE la que trae por defecto: hay que nombrar a todos los servicios que publican
# en él. En gastos-alertas, Budgets y las alarmas de CloudWatch (la de la DLQ de los tickets, módulo 86b); en
# gastos-presupuesto-superado, solo Budgets. El resumen diario publica con su rol (misma cuenta): no hace falta aquí.
locals {
  publican_en = {
    alertas     = { arn = aws_sns_topic.alertas.arn, servicios = ["budgets.amazonaws.com", "cloudwatch.amazonaws.com"] }
    presupuesto = { arn = aws_sns_topic.presupuesto.arn, servicios = ["budgets.amazonaws.com"] }
  }
}

data "aws_iam_policy_document" "publican_en" {
  for_each = local.publican_en
  dynamic "statement" {
    for_each = each.value.servicios
    content {
      sid       = replace(split(".", statement.value)[0], "-", "")
      actions   = ["sns:Publish"]
      resources = [each.value.arn]
      principals {
        type        = "Service"
        identifiers = [statement.value]
      }
      condition {
        test     = "StringEquals"
        variable = "aws:SourceAccount" # solo los presupuestos y las alarmas de ESTA cuenta (el "confused deputy")
        values   = [local.cuenta]
      }
    }
  }
}

resource "aws_sns_topic_policy" "publican_en" {
  for_each = local.publican_en
  arn      = each.value.arn
  policy   = data.aws_iam_policy_document.publican_en[each.key].json
}

# ── El presupuesto ──
resource "aws_budgets_budget" "mensual" {
  name         = "gastos-mensual"
  budget_type  = "COST"
  limit_amount = tostring(var.presupuesto_mensual)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit = false # LO IMPORTANTE: sin esto, con créditos el gasto es 0 y nunca avisa
    include_refund = false
  }

  dynamic "notification" {
    for_each = { 50 = "ACTUAL", 80 = "ACTUAL", 99 = "FORECASTED" } # 99: la previsión de que se pase
    content {
      comparison_operator       = "GREATER_THAN"
      threshold                 = notification.key
      threshold_type            = "PERCENTAGE"
      notification_type         = notification.value
      subscriber_sns_topic_arns = [aws_sns_topic.alertas.arn]
    }
  }
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.presupuesto.arn] # el email y el freno
  }
  depends_on = [aws_sns_topic_policy.publican_en]
}

# ── Anomalías: un gasto raro por servicio, aunque no llegue al presupuesto ──
resource "aws_ce_anomaly_monitor" "servicios" {
  name              = "gastos-servicios"
  monitor_type      = "DIMENSIONAL"
  monitor_dimension = "SERVICE"
}

resource "aws_ce_anomaly_subscription" "email" {
  name             = "gastos-anomalias"
  frequency        = "DAILY"
  monitor_arn_list = [aws_ce_anomaly_monitor.servicios.arn]
  subscriber {
    type    = "EMAIL"
    address = var.alertas_email
  }
  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      match_options = ["GREATER_THAN_OR_EQUAL"]
      values        = ["5"] # dólares: menos que eso es ruido
    }
  }
}

# ── Las dos Lambdas (Python sin dependencias: el runtime trae boto3) ──
data "archive_file" "costes" {
  type        = "zip"
  source_dir  = "${path.module}/../aws/costes"
  excludes    = ["tests", "tests/test_costes.py", "__pycache__"]
  output_path = "${path.module}/.terraform/costes.zip"
}

locals {
  lambdas_costes = {
    resumen = { handler = "resumen_diario.manejar", segundos = 30 }
    freno   = { handler = "apagar.manejar", segundos = 30 }
  }
}

resource "aws_cloudwatch_log_group" "costes" {
  for_each          = local.lambdas_costes
  name              = "/aws/lambda/gastos-costes-${each.key}"
  retention_in_days = 30
}

resource "aws_iam_role" "costes" {
  for_each           = local.lambdas_costes
  name               = "gastos-costes-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.lambda_asume.json
}

data "aws_iam_policy_document" "costes" {
  for_each = local.lambdas_costes
  statement {
    sid       = "SusLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.costes[each.key].arn}:*"]
  }
  dynamic "statement" {
    for_each = each.key == "resumen" ? [1] : []
    content {
      sid       = "LeerLaFactura" # Cost Explorer no admite permisos por recurso: "*" o nada
      actions   = ["ce:GetCostAndUsage", "ce:GetCostForecast"]
      resources = ["*"]
    }
  }
  dynamic "statement" {
    for_each = each.key == "resumen" ? [1] : []
    content {
      sid       = "AvisarPorEmail"
      actions   = ["sns:Publish"]
      resources = [aws_sns_topic.alertas.arn]
    }
  }
  dynamic "statement" {
    for_each = each.key == "freno" ? [1] : []
    content {
      sid       = "VerLasMaquinas" # DescribeInstances tampoco admite permisos por recurso
      actions   = ["ec2:DescribeInstances"]
      resources = ["*"]
    }
  }
  dynamic "statement" {
    for_each = each.key == "freno" ? [1] : []
    content {
      sid       = "PararSoloLaDeGastos"
      actions   = ["ec2:StopInstances"]
      resources = ["arn:aws:ec2:${var.region}:${local.cuenta}:instance/*"]
      condition {
        test     = "StringEquals"
        variable = "aws:ResourceTag/Name"
        values   = ["gastos"]
      }
    }
  }
}

resource "aws_iam_role_policy" "costes" {
  for_each = local.lambdas_costes
  name     = "gastos-costes-${each.key}"
  role     = aws_iam_role.costes[each.key].id
  policy   = data.aws_iam_policy_document.costes[each.key].json
}

resource "aws_lambda_function" "costes" {
  for_each         = local.lambdas_costes
  function_name    = "gastos-costes-${each.key}"
  role             = aws_iam_role.costes[each.key].arn
  runtime          = "python3.13"
  handler          = each.value.handler
  filename         = data.archive_file.costes.output_path
  source_code_hash = data.archive_file.costes.output_base64sha256
  timeout          = each.value.segundos
  memory_size      = 128
  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.costes[each.key].name
  }
  environment {
    variables = { TEMA_ARN = aws_sns_topic.alertas.arn }
  }
}

# El resumen, cada mañana a las 8:00 de Madrid (EventBridge Scheduler entiende zonas horarias: un cron en UTC
# cambiaría de hora dos veces al año)
data "aws_iam_policy_document" "scheduler_asume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "gastos-costes-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_asume.json
}

data "aws_iam_policy_document" "scheduler" {
  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = [aws_lambda_function.costes["resumen"].arn]
  }
}

resource "aws_iam_role_policy" "scheduler" {
  name   = "gastos-costes-scheduler"
  role   = aws_iam_role.scheduler.id
  policy = data.aws_iam_policy_document.scheduler.json
}

resource "aws_scheduler_schedule" "resumen" {
  name                         = "gastos-costes-resumen"
  schedule_expression          = "cron(0 8 * * ? *)"
  schedule_expression_timezone = "Europe/Madrid"
  flexible_time_window {
    mode = "OFF"
  }
  target {
    arn      = aws_lambda_function.costes["resumen"].arn
    role_arn = aws_iam_role.scheduler.arn
  }
}

# El freno escucha el tema del 100 %
resource "aws_sns_topic_subscription" "freno" {
  topic_arn = aws_sns_topic.presupuesto.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.costes["freno"].arn
}

resource "aws_lambda_permission" "freno" {
  statement_id  = "DesdeElPresupuesto"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.costes["freno"].function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.presupuesto.arn
}

# ── La red de seguridad: la alarma de facturación (necesita "Receive CloudWatch billing alerts" en las
#    preferencias de Billing, una vez, a mano). Solo en us-east-1, con su propio tema. EstimatedCharges es la
#    factura estimada del mes; la documentación de CloudWatch no dice cómo cuenta los créditos, así que no se
#    cuenta con ella para avisar mientras quedan: eso lo hacen el presupuesto y el resumen, que miden el bruto ──
resource "aws_sns_topic" "facturacion" {
  provider = aws.virginia
  name     = "gastos-facturacion"
}

resource "aws_sns_topic_subscription" "facturacion" {
  provider  = aws.virginia
  topic_arn = aws_sns_topic.facturacion.arn
  protocol  = "email"
  endpoint  = var.alertas_email
}

resource "aws_cloudwatch_metric_alarm" "facturacion" {
  provider            = aws.virginia
  alarm_name          = "gastos-facturacion"
  alarm_description   = "La factura estimada del mes pasa del presupuesto (${var.presupuesto_mensual} $)"
  namespace           = "AWS/Billing"
  metric_name         = "EstimatedCharges"
  dimensions          = { Currency = "USD" }
  statistic           = "Maximum"
  period              = 21600 # se actualiza unas veces al día: cada 6 h basta
  evaluation_periods  = 1
  threshold           = var.presupuesto_mensual
  comparison_operator = "GreaterThanThreshold"
  alarm_actions       = [aws_sns_topic.facturacion.arn]
}
