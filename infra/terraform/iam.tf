# infra/terraform/iam.tf — el rol de la EC2 (módulo 86): lo justo, recurso a recurso y sin "*"
#
# Las dos apps (producción y staging) viven en la misma máquina: su rol puede lo de las dos. Aislarlas del todo
# pediría una máquina (y un rol) por entorno: el doble de coste. Lo que sí queda separado: los buckets, las colas,
# los parámetros de SSM y los usuarios de la base de datos de cada entorno.

data "aws_iam_policy_document" "ec2_asume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ec2" {
  name               = "gastos-ec2"
  assume_role_policy = data.aws_iam_policy_document.ec2_asume.json
}

# Session Manager (la consola sin SSH) y Run Command (los despliegues del CI): la política gestionada de AWS
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "ec2" {
  statement {
    sid       = "ArchivosDeLosHogares"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [for b in aws_s3_bucket.archivos : "${b.arn}/*"]
  }
  statement {
    sid       = "ListarArchivos" # django-storages comprueba si un nombre existe antes de guardar
    actions   = ["s3:ListBucket"]
    resources = [for b in aws_s3_bucket.archivos : b.arn]
  }
  statement {
    sid       = "LeerDespliegues" # lo que arranque.sh necesita para levantar la última versión
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.despliegues.arn}/*"]
  }
  statement {
    sid       = "EncolarTickets" # módulo 86b
    actions   = ["sqs:SendMessage"]
    resources = [for c in aws_sqs_queue.tickets : c.arn]
  }
  statement {
    # SecureString con la clave aws/ssm: no hace falta permiso de KMS aparte. Módulo 120: debajo, uno por servicio
    # (/gastos/<entorno>/<servicio>/). La máquina los lee TODOS (desplegar-desde-ssm.sh reparte a cada contenedor lo
    # suyo): con un solo rol para la EC2 (y hop limit 2), separar de verdad por servicio pediría un rol por tarea
    sid     = "SecretosDeSusEntornos"
    actions = ["ssm:GetParametersByPath", "ssm:GetParameters"]
    resources = flatten([for e in local.entornos : [
      "arn:aws:ssm:${var.region}:${local.cuenta}:parameter/gastos/${e}",
      "arn:aws:ssm:${var.region}:${local.cuenta}:parameter/gastos/${e}/*",
    ]])
  }
  statement {
    sid     = "EntrarEnAurora" # un token de IAM por conexión, para cada usuario de la base de datos
    actions = ["rds-db:connect"]
    resources = [
      for u in local.usuarios_bd : "arn:aws:rds-db:${var.region}:${local.cuenta}:dbuser:${data.aws_rds_cluster.gastos.cluster_resource_id}/${u}"
    ]
  }
}

resource "aws_iam_role_policy" "ec2" {
  name   = "gastos-ec2"
  role   = aws_iam_role.ec2.id
  policy = data.aws_iam_policy_document.ec2.json
}

resource "aws_iam_instance_profile" "ec2" {
  name = "gastos-ec2"
  role = aws_iam_role.ec2.name
}
