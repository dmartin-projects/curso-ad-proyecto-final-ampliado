#!/usr/bin/env bash
# infra/aws/bloquear-imds.sh — ejercicio 3 del módulo 120: los contenedores que no necesitan AWS (el maquetador), sin
# acceso al IMDS (169.254.169.254).
#   sudo infra/aws/bloquear-imds.sh gastos            # el COMPOSE_PROJECT_NAME del entorno (lo llama desplegar.sh)
#
# Con http_put_response_hop_limit = 2 (infra/terraform/ec2.tf), CUALQUIER contenedor puede pedir al IMDS las
# credenciales del rol de la EC2 (y con ellas leer de SSM los secretos de todos los servicios). El maquetador no
# necesita AWS para nada (sus PDF salen por gRPC), y es el que convierte HTML en PDF: el clásico de SSRF. Un DROP en la
# cadena DOCKER-USER (la que Docker deja para reglas propias, y que evalúa antes que las suyas) corta su tráfico al
# IMDS, sin tocar a los demás contenedores.
#
# Qué contenedores: los del proyecto con la etiqueta gastos.imds=bloqueado, que cada servicio declara en
# compose.prod.yaml (`labels`). Así el script no lleva una lista de servicios que mantener aparte: un servicio nuevo sin
# AWS se protege con su etiqueta, al lado del resto de su configuración.
#
# Por IP de contenedor: cambia cada vez que Compose lo recrea, así que la regla se rehace en cada despliegue (cadena
# propia, vaciada y rellenada: idempotente). Un contenedor nuevo entre `up` y este script tiene unos segundos sin
# regla. Si el maquetador necesitara S3 (sus propios PDF), tendría que usar credenciales propias o URL prefirmadas que
# le mande Django: el rol de la máquina, nunca. En una empresa: un rol por tarea (ECS task roles, EKS Pod Identity).
# No se puede probar fuera de una EC2 (no hay IMDS): comprueba con
#   docker compose exec maquetador python -c "import urllib.request as u; u.urlopen('http://169.254.169.254/', timeout=2)"
# (TimeoutError con la regla; la respuesta del IMDS sin ella).
set -euo pipefail
PROYECTO="${1:?Uso: $0 COMPOSE_PROJECT_NAME}"
[[ $PROYECTO =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "❌ Proyecto no válido: $PROYECTO"; exit 1; }
CADENA="GASTOS-IMDS-${PROYECTO^^}"
CADENA="${CADENA:0:28}" # iptables: nombres de cadena de 28 caracteres como mucho

iptables -N "$CADENA" 2>/dev/null || iptables -F "$CADENA"
iptables -C DOCKER-USER -j "$CADENA" 2>/dev/null || iptables -I DOCKER-USER 1 -j "$CADENA"

n=0
servicios=()
for id in $(docker ps -q --filter "label=com.docker.compose.project=$PROYECTO" --filter "label=gastos.imds=bloqueado"); do
  servicios+=("$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}' "$id")")
  for ip in $(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$id"); do
    iptables -A "$CADENA" -s "$ip" -d 169.254.169.254 -j DROP
    n=$((n + 1))
  done
done
echo "✅ $CADENA: $n IP sin acceso al IMDS (${servicios[*]:-ningún contenedor con gastos.imds=bloqueado})"
