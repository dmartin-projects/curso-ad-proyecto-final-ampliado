# infra/terraform/tests/plan.tftest.hcl — terraform test, SIN credenciales ni red (módulo 86): los providers
# son simulados (mock_provider) y se comprueba lo que se va a crear: la máquina bajo demanda, sus permisos, las
# colas de los tickets, el DNS y Vercel.

mock_provider "aws" {
  # Los ARN que usan otros recursos: el simulado inventaría cadenas que no lo son
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:eu-west-1:123456789012:gastos-alertas" }
  }
  mock_resource "aws_sqs_queue" {
    defaults = { arn = "arn:aws:sqs:eu-west-1:123456789012:gastos-tickets", url = "https://sqs.eu-west-1.amazonaws.com/123456789012/gastos-tickets" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/gastos" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-west-1:123456789012:log-group:/aws/lambda/gastos-tickets" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:eu-west-1:123456789012:function:gastos-tickets" }
  }
  mock_resource "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::gastos-bucket" }
  }
  mock_resource "aws_ecr_repository" {
    defaults = { arn = "arn:aws:ecr:eu-west-1:123456789012:repository/gastos-lambda-tickets", repository_url = "123456789012.dkr.ecr.eu-west-1.amazonaws.com/gastos-lambda-tickets" }
  }
  mock_resource "aws_ce_anomaly_monitor" {
    defaults = { arn = "arn:aws:ce::123456789012:anomalymonitor/gastos" }
  }
  mock_data "aws_iam_policy_document" { # el simulado inventaría el JSON; los roles exigen uno válido
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_caller_identity.yo
    values = { account_id = "123456789012" }
  }
  override_data {
    target = data.aws_vpc.defecto
    values = { id = "vpc-0abc" }
  }
  override_data {
    target = data.aws_ssm_parameter.ubuntu
    values = { value = "ami-0ubuntu2404" }
  }
  override_data {
    target = data.aws_rds_cluster.gastos
    values = { cluster_resource_id = "cluster-ABCDEF", endpoint = "gastos.cluster-x.eu-west-1.rds.amazonaws.com" }
  }
  override_resource {
    target = aws_eip.gastos
    values = { public_ip = "203.0.113.10" }
  }
}

mock_provider "aws" {
  alias = "virginia" # la alarma de facturación (us-east-1)
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:gastos-facturacion" }
  }
}

mock_provider "vercel" {
  override_data {
    target = data.vercel_domain_config.produccion
    values = { recommended_cname = "d1d4fc829fe7bc7c.vercel-dns-017.com." }
  }
  override_data {
    target = data.vercel_domain_config.staging
    values = { recommended_cname = "d1d4fc829fe7bc7c.vercel-dns-017.com." }
  }
}

mock_provider "hostinger" {}

variables {
  dominio                   = "tudominio.com"
  vercel_equipo             = "davids-projects"
  github_repo               = "david/gastos"
  alertas_email             = "alertas@tudominio.com"
  origen_secreto_produccion = "secreto-de-produccion"
  origen_secreto_staging    = "secreto-de-staging"
}

run "apagada" {
  command = apply # con providers simulados: no toca nada real

  assert {
    condition     = length(aws_instance.gastos) == 0 && length(aws_eip_association.gastos) == 0
    error_message = "Con encendida = false no hay máquina (ni asociación de IP)"
  }
  assert {
    condition     = hostinger_dns_record.api_produccion.value == "203.0.113.10" && hostinger_dns_record.api_staging.value == "203.0.113.10"
    error_message = "El DNS apunta a la Elastic IP, exista o no la máquina"
  }
  assert {
    condition     = length(aws_lambda_function.tickets) == 0 && length(aws_sqs_queue.tickets) == 2
    error_message = "Sin imagen en ECR no hay Lambdas, pero las colas (una por entorno) sí"
  }
}

run "encendida" {
  command = apply
  variables {
    encendida = true
  }
  assert {
    condition     = aws_instance.gastos[0].instance_type == "m7i-flex.large" && aws_instance.gastos[0].ami == "ami-0ubuntu2404"
    error_message = "Una m7i-flex.large con la última Ubuntu 24.04"
  }
  assert {
    condition     = aws_instance.gastos[0].metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 obligatorio: un SSRF no debe poder leer las credenciales del rol"
  }
  assert {
    condition     = aws_instance.gastos[0].root_block_device[0].encrypted
    error_message = "El disco, cifrado"
  }
  assert {
    condition     = alltrue([for r in aws_vpc_security_group_ingress_rule.web : r.from_port != 22]) && length(aws_vpc_security_group_ingress_rule.web) == 3
    error_message = "Solo 80, 443 y 443/UDP: nada de SSH (se entra con Session Manager)"
  }
  assert {
    condition     = aws_eip_association.gastos[0].allocation_id == aws_eip.gastos.id
    error_message = "La máquina nueva recibe la Elastic IP de siempre"
  }
}

run "tickets" {
  command = apply
  variables {
    lambda_imagen_tag = "sha-1a2b3c4"
  }
  assert {
    condition     = aws_lambda_function.tickets["produccion"].environment[0].variables.TICKETS_API_URL == "https://api.gastos.tudominio.com" && aws_lambda_function.tickets["staging"].environment[0].variables.TICKETS_API_URL == "https://api.staging.gastos.tudominio.com"
    error_message = "Cada Lambda habla con la API de su entorno"
  }
  assert {
    condition     = !contains(keys(aws_lambda_function.tickets["produccion"].environment[0].variables), "IA_API_KEY")
    error_message = "Los secretos no van en variables de entorno: los lee de SSM al arrancar"
  }
  assert {
    condition     = aws_lambda_function.tickets["staging"].environment[0].variables.SSM_PREFIJO == "/gastos/staging/backend"
    error_message = "Módulo 120: la Lambda lee los secretos de Django, en su prefijo de servicio (backend)"
  }
  assert {
    condition     = aws_sqs_queue.tickets["produccion"].visibility_timeout_seconds >= 6 * aws_lambda_function.tickets["produccion"].timeout
    error_message = "visibility timeout ≥ 6 × el timeout de la Lambda (si no, dos lecturas a la vez del mismo ticket)"
  }
  assert {
    condition     = jsondecode(aws_sqs_queue.tickets["staging"].redrive_policy).maxReceiveCount == 3
    error_message = "Tres entregas fallidas y a la DLQ"
  }
  assert {
    condition     = aws_lambda_event_source_mapping.tickets["produccion"].function_response_types == toset(["ReportBatchItemFailures"])
    error_message = "Partial batch response: solo vuelven a la cola los mensajes que fallan"
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.dlq) == 2 && aws_cloudwatch_metric_alarm.dlq["produccion"].alarm_actions == toset([aws_sns_topic.alertas.arn])
    error_message = "Una alarma por DLQ, que avisa por email"
  }
}

run "permisos" {
  command = apply
  assert {
    condition = contains(flatten([for s in data.aws_iam_policy_document.ec2.statement : s.resources if s.sid == "EntrarEnAurora"]),
    "arn:aws:rds-db:eu-west-1:123456789012:dbuser:cluster-ABCDEF/gastos_staging_asistente_sql")
    error_message = "La EC2 entra en Aurora como cada usuario de cada entorno (también el rol del text-to-SQL de staging)"
  }
  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.ec2.statement : !contains(s.resources, "*")])
    error_message = "El rol de la EC2, sin \"*\""
  }
  assert {
    condition     = toset(flatten([for s in data.aws_iam_policy_document.github_asume.statement : [for c in s.condition : c.values if c.variable == "token.actions.githubusercontent.com:sub"]])) == toset(["repo:david/gastos:environment:produccion", "repo:david/gastos:environment:staging"])
    error_message = "El rol de despliegue, solo para los environments de ESTE repo"
  }
  assert {
    condition     = alltrue([for s in data.aws_iam_policy_document.tickets["produccion"].statement : !contains(s.actions, "s3:GetObject") && !anytrue([for a in s.actions : startswith(a, "rds")])])
    error_message = "La Lambda no toca S3 ni la base de datos: se lo da la API"
  }
}

run "costes" {
  command = apply
  assert {
    condition     = one(aws_budgets_budget.mensual.cost_types).include_credit == false
    error_message = "El presupuesto mide el gasto BRUTO: con créditos, el neto es 0 y nunca avisaría"
  }
  assert {
    condition     = length(aws_budgets_budget.mensual.notification) == 4
    error_message = "Avisos al 50 % y al 80 %, por previsión, y el 100 %"
  }
  assert {
    condition     = anytrue([for n in aws_budgets_budget.mensual.notification : n.threshold == 100 && n.notification_type == "ACTUAL" && contains(n.subscriber_sns_topic_arns, aws_sns_topic.presupuesto.arn)])
    error_message = "Al 100 %, el tema que escucha el freno"
  }
  assert {
    condition     = aws_sns_topic_subscription.freno.protocol == "lambda" && aws_sns_topic_subscription.freno.topic_arn == aws_sns_topic.presupuesto.arn
    error_message = "El freno (la Lambda que para la EC2) escucha el 100 %"
  }
  assert {
    condition     = aws_scheduler_schedule.resumen.schedule_expression_timezone == "Europe/Madrid"
    error_message = "El resumen, a las 8:00 de Madrid todo el año (no en UTC)"
  }
  assert {
    condition = alltrue([for s in data.aws_iam_policy_document.costes["freno"].statement :
    s.sid != "PararSoloLaDeGastos" || anytrue([for c in s.condition : c.variable == "aws:ResourceTag/Name" && contains(c.values, "gastos")])])
    error_message = "El freno solo puede parar la máquina con la etiqueta Name=gastos"
  }
  assert {
    condition     = aws_cloudwatch_metric_alarm.facturacion.namespace == "AWS/Billing" && aws_cloudwatch_metric_alarm.facturacion.threshold == 30
    error_message = "La alarma de facturación, al presupuesto"
  }
  assert {
    condition = alltrue([for servicio in ["budgets.amazonaws.com", "cloudwatch.amazonaws.com"] :
      anytrue([for s in data.aws_iam_policy_document.publican_en["alertas"].statement :
    anytrue([for p in s.principals : contains(p.identifiers, servicio)])])])
    error_message = "En gastos-alertas publican Budgets y la alarma de la DLQ (CloudWatch): la política sustituye a la de por defecto"
  }
}

run "dns_y_vercel" {
  command = apply # con providers simulados: no toca nada real

  assert {
    condition     = hostinger_dns_record.api_produccion.name == "api.gastos" && hostinger_dns_record.api_produccion.type == "A"
    error_message = "api.gastos: registro A a la Elastic IP"
  }
  assert {
    condition     = hostinger_dns_record.api_staging.name == "api.staging.gastos" && hostinger_dns_record.api_staging.type == "A"
    error_message = "api.staging.gastos: registro A a la Elastic IP"
  }
  assert {
    condition     = hostinger_dns_record.front_produccion.type == "CNAME" && hostinger_dns_record.front_produccion.value == "d1d4fc829fe7bc7c.vercel-dns-017.com"
    error_message = "gastos: CNAME al valor que recomienda Vercel, sin el punto final"
  }
  assert {
    condition     = alltrue([for r in [hostinger_dns_record.front_produccion, hostinger_dns_record.front_staging, hostinger_dns_record.api_produccion, hostinger_dns_record.api_staging] : r.zone == "tudominio.com" && r.name != "@" && r.name != "www"])
    error_message = "Nunca se tocan la raíz ni www del dominio"
  }
  assert {
    condition     = vercel_project_environment_variable.api_produccion.target == toset(["production"]) && vercel_project_environment_variable.api_produccion.value == "https://api.gastos.tudominio.com"
    error_message = "Producción (Vercel) → API de producción"
  }
  assert {
    condition     = vercel_project_environment_variable.api_staging.target == toset(["preview"]) && vercel_project_environment_variable.api_staging.value == "https://api.staging.gastos.tudominio.com"
    error_message = "Previews y staging (Vercel) → API de staging"
  }
  assert {
    condition     = vercel_project_domain.staging.git_branch == "main" && vercel_project_domain.produccion.git_branch == null
    error_message = "El dominio de staging, de la rama main (si no, Vercel lo asignaría a producción)"
  }
  assert {
    condition     = length(hostinger_dns_record.correo_mx) == 0
    error_message = "Sin los valores de Resend, no se crean registros de correo"
  }
}

run "correo" {
  command = apply
  variables {
    resend_mx      = "feedback-smtp.eu-west-1.amazonses.com"
    resend_dkim    = "p=MIGfMA0prueba"
    dmarc_informes = "dmarc@tudominio.com"
  }
  assert {
    condition     = hostinger_dns_record.correo_mx[0].name == "send.gastos" && hostinger_dns_record.correo_mx[0].value == "10 feedback-smtp.eu-west-1.amazonses.com"
    error_message = "MX de rebotes en send.gastos"
  }
  assert {
    condition     = hostinger_dns_record.correo_dmarc[0].name == "_dmarc.gastos" && startswith(hostinger_dns_record.correo_dmarc[0].value, "v=DMARC1; p=none")
    error_message = "DMARC en _dmarc.gastos, empezando por p=none"
  }
  assert {
    condition     = !contains([for r in concat(hostinger_dns_record.correo_mx, hostinger_dns_record.correo_spf, hostinger_dns_record.correo_dkim, hostinger_dns_record.correo_dmarc) : r.name], "gastos")
    error_message = "Ningún registro de correo en 'gastos' (es un CNAME a Vercel: no admite más registros)"
  }
}
