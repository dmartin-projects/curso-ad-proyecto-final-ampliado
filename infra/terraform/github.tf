# infra/terraform/github.tf — GitHub Actions entra en AWS con OIDC: sin claves de larga duración (módulo 86)
#
# El workflow pide a GitHub un token firmado que dice "soy el repo X, en el environment Y" y lo cambia en STS por
# credenciales que duran una hora. Ni AWS_ACCESS_KEY_ID en los secretos de GitHub, ni nada que rotar.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_asume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      # Solo los jobs de ESTE repo que corren en un environment (con sus reglas de protección), no cualquier rama
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [for e in local.entornos : "repo:${var.github_repo}:environment:${e}"]
    }
  }
}

resource "aws_iam_role" "despliegue" {
  name                 = "gastos-despliegue"
  assume_role_policy   = data.aws_iam_policy_document.github_asume.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "despliegue" {
  statement {
    sid       = "SubirElPaquete"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.despliegues.arn}/*"]
  }
  statement {
    sid       = "DesplegarEnLaMaquina" # Run Command, solo en la máquina con la etiqueta Name=gastos
    actions   = ["ssm:SendCommand"]
    resources = ["arn:aws:ec2:${var.region}:${local.cuenta}:instance/*"]
    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/Name"
      values   = ["gastos"]
    }
  }
  statement {
    sid       = "SoloEseDocumento"
    actions   = ["ssm:SendCommand"]
    resources = ["arn:aws:ssm:${var.region}::document/AWS-RunShellScript"]
  }
  statement {
    sid       = "SubirLaImagenDeLaLambda"
    actions   = ["ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:BatchGetImage"]
    resources = [aws_ecr_repository.lambda.arn]
  }
  statement {
    sid       = "ActualizarLaLambda"
    actions   = ["lambda:UpdateFunctionCode", "lambda:GetFunction"]
    resources = ["arn:aws:lambda:${var.region}:${local.cuenta}:function:gastos-tickets-*"]
  }
  statement {
    # Estas acciones no admiten permisos por recurso en IAM: o "*" o nada (lo dice la referencia de cada servicio).
    # Solo leen (qué máquina hay, cómo fue el comando) o dan el token de login de ECR
    sid       = "SinPermisosPorRecurso"
    actions   = ["ec2:DescribeInstances", "ssm:GetCommandInvocation", "ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "despliegue" {
  name   = "gastos-despliegue"
  role   = aws_iam_role.despliegue.id
  policy = data.aws_iam_policy_document.despliegue.json
}
