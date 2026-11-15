# infra/terraform/ec2.tf — la máquina, BAJO DEMANDA (módulo 86): existe solo con encendida = true
#
# Lo que vive en ella es de paso (Redis, RabbitMQ, Kafka, los .env): los datos están en Aurora y en S3. Destruirla
# no pierde nada, y al crearla otra vez se levanta sola con la última versión desplegada de cada entorno
# (arranque.sh.tftpl). La IP es una Elastic IP que NO se destruye: el DNS no cambia nunca.

# La red por defecto de la región: subredes públicas, sin NAT Gateway (que cuesta ~35 $/mes aunque no se use)
data "aws_vpc" "defecto" {
  default = true
}

# La última Ubuntu 24.04 de Canonical (amd64, como m7i-flex), publicada en SSM: sin buscar AMIs a mano
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

# El cortafuegos: solo Caddy. Ni el 22: se entra con Session Manager (sin claves SSH que guardar ni puerto abierto)
resource "aws_security_group" "gastos" {
  name        = "gastos"
  description = "Caddy: HTTP (certificados), HTTPS y HTTP/3. Sin SSH: Session Manager"
  vpc_id      = data.aws_vpc.defecto.id
}

resource "aws_vpc_security_group_ingress_rule" "web" {
  for_each          = { http = ["tcp", 80], https = ["tcp", 443], http3 = ["udp", 443] }
  security_group_id = aws_security_group.gastos.id
  description       = each.key
  ip_protocol       = each.value[0]
  from_port         = each.value[1]
  to_port           = each.value[1]
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_egress_rule" "todo" {
  security_group_id = aws_security_group.gastos.id
  description       = "Salida: imagenes, Aurora (gateway), S3, SQS, IA, correo"
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_instance" "gastos" {
  count                  = var.encendida ? 1 : 0
  ami                    = data.aws_ssm_parameter.ubuntu.value
  instance_type          = var.tipo_instancia
  iam_instance_profile   = aws_iam_instance_profile.ec2.name
  vpc_security_group_ids = [aws_security_group.gastos.id]
  user_data = templatefile("${path.module}/arranque.sh.tftpl", {
    region      = var.region
    despliegues = aws_s3_bucket.despliegues.bucket
  })
  user_data_replace_on_change = true # un arranque distinto es una máquina nueva: es de paso

  metadata_options {
    http_tokens                 = "required" # IMDSv2: un SSRF en la app no puede leer las credenciales del rol
    http_put_response_hop_limit = 2          # 2: los contenedores (un salto más) sí llegan al rol de la máquina
  }

  root_block_device {
    volume_size           = var.disco_gb
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true # nada que conservar: los datos están en Aurora y en S3
  }

  tags = { Name = "gastos" }
}

# La IP fija: se reserva una vez y se asocia a la máquina que haya. Una IPv4 pública cuesta ~3,6 $/mes, asociada o
# no; a cambio, api.gastos y api.staging.gastos apuntan siempre al mismo sitio
resource "aws_eip" "gastos" {
  domain = "vpc"
  tags   = { Name = "gastos" }
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_eip_association" "gastos" {
  count         = var.encendida ? 1 : 0
  instance_id   = aws_instance.gastos[0].id
  allocation_id = aws_eip.gastos.id
}
