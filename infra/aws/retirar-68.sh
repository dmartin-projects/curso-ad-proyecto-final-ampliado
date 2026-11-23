#!/usr/bin/env bash
# infra/aws/retirar-68.sh — lo que el módulo 68 creó a mano, fuera, ANTES del primer terraform apply (módulo 86).
# Terraform crea el rol y el perfil "gastos-ec2" y el security group "gastos" con los MISMOS nombres que el 68: el
# plan sale limpio (Terraform no conoce lo que no está en su estado) y el apply falla con un nombre duplicado. No se
# importan: el security group del 68 trae el puerto 22 abierto y el rol, su política de las copias.
# Antes de ejecutarlo: la copia de PostgreSQL de la máquina vieja, FUERA de ella (§7). Termina esa máquina.
#   AWS_PROFILE=gastos infra/aws/retirar-68.sh
# Solo toca recursos SIN la etiqueta gestionado=terraform (la que pone Terraform a todo lo suyo): ejecutarlo dos
# veces, o después del apply, no borra nada de lo del 86. Los buckets del 68 no se tocan (ver el final).
# shellcheck disable=SC2016 # las comillas invertidas de --query son literales de JMESPath, no del shell
set -euo pipefail
REGION="${REGION:-eu-west-1}"
export AWS_DEFAULT_REGION="$REGION"
del_68() { [[ $(aws "$@" --output text) != terraform ]]; } # ¿no tiene gestionado=terraform?

INSTANCIAS=$(aws ec2 describe-instances --filters Name=tag:Name,Values=gastos \
  Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[?!(Tags[?Key==`gestionado`].Value | [0] == `terraform`)].InstanceId' --output text)
echo "Se van a borrar: la máquina ${INSTANCIAS:-(ninguna)}, su Elastic IP, el rol y el perfil gastos-ec2,"
echo "el security group gastos y la clave SSH gastos (los del módulo 68)."
read -r -p "¿Tienes la copia de PostgreSQL fuera de la máquina? Escribe 'retirar' para seguir: " RESPUESTA
[[ $RESPUESTA == retirar ]] || { echo "Nada borrado."; exit 1; }

# 1. La máquina (y con ella, quien usa el perfil y el security group)
if [[ -n $INSTANCIAS ]]; then
  # shellcheck disable=SC2086
  aws ec2 terminate-instances --instance-ids $INSTANCIAS >/dev/null
  # shellcheck disable=SC2086
  aws ec2 wait instance-terminated --instance-ids $INSTANCIAS
fi

# 2. La Elastic IP: sin asociar también cuesta (módulo 68)
for EIP in $(aws ec2 describe-addresses --filters Name=tag:Name,Values=gastos \
  --query 'Addresses[?!(Tags[?Key==`gestionado`].Value | [0] == `terraform`)].AllocationId' --output text); do
  aws ec2 release-address --allocation-id "$EIP"
done

# 3. El perfil y el rol: primero sacar el rol del perfil y borrar sus políticas, si no IAM no deja borrarlos
if aws iam get-role --role-name gastos-ec2 >/dev/null 2>&1 &&
  del_68 iam list-role-tags --role-name gastos-ec2 --query 'Tags[?Key==`gestionado`].Value | [0]'; then
  if aws iam get-instance-profile --instance-profile-name gastos-ec2 >/dev/null 2>&1; then
    aws iam remove-role-from-instance-profile --instance-profile-name gastos-ec2 --role-name gastos-ec2 || true
    aws iam delete-instance-profile --instance-profile-name gastos-ec2
  fi
  for P in $(aws iam list-role-policies --role-name gastos-ec2 --query PolicyNames --output text); do
    aws iam delete-role-policy --role-name gastos-ec2 --policy-name "$P"
  done
  for P in $(aws iam list-attached-role-policies --role-name gastos-ec2 --query 'AttachedPolicies[].PolicyArn' --output text); do
    aws iam detach-role-policy --role-name gastos-ec2 --policy-arn "$P"
  done
  aws iam delete-role --role-name gastos-ec2
fi

# 4. El security group (el del puerto 22) y la clave SSH: en el 86 no hay SSH
for SG in $(aws ec2 describe-security-groups --filters Name=group-name,Values=gastos \
  --query 'SecurityGroups[?!(Tags[?Key==`gestionado`].Value | [0] == `terraform`)].GroupId' --output text); do
  aws ec2 delete-security-group --group-id "$SG"
done
aws ec2 delete-key-pair --key-name gastos >/dev/null 2>&1 || true

CUENTA=$(aws sts get-caller-identity --query Account --output text)
echo "✅ Retirado lo del módulo 68. Ya puedes hacer terraform apply."
echo "   Los buckets siguen ahí: gastos-archivos-$CUENTA se copia al de producción tras el apply (§7) y luego"
echo "   se borra a mano, como gastos-copias-$CUENTA (aws s3 rb s3://… --force)."
