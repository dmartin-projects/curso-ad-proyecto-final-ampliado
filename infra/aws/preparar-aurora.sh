#!/usr/bin/env bash
# infra/aws/preparar-aurora.sh — las bases de datos y los usuarios de Gastos en Aurora (módulos 85, 86 y 101).
# Idempotente: se puede ejecutar otra vez. Desde tu ordenador, como el usuario administrador (postgres) con IAM.
#
# Producción y staging comparten clúster: cada uno con SU base de datos y SUS usuarios (los roles son del clúster
# entero, por eso staging lleva sufijo). Ninguno tiene contraseña: todos entran con IAM (rds_iam).
#   - gastos[_staging]: dueño de su base de datos. CREATEROLE y rds_iam WITH ADMIN OPTION: su migración crea el
#     rol del text-to-SQL y preparar_rol_sql le da LOGIN y rds_iam
#   - estadisticas[_staging]: el servicio del módulo 85, dueño de SU base de datos; no puede abrir la de Django
#   AWS_PROFILE=gastos infra/aws/preparar-aurora.sh
set -euo pipefail
REGION="${REGION:-eu-west-1}"
CLUSTER="${CLUSTER:-gastos}"
HOST=$(aws rds describe-db-clusters --region "$REGION" --db-cluster-identifier "$CLUSTER" --query 'DBClusters[0].Endpoint' --output text)
export PGPASSWORD
PGPASSWORD=$(aws rds generate-db-auth-token --region "$REGION" --hostname "$HOST" --port 5432 --username postgres)
# El certificado: el internet access gateway presenta uno de las Amazon Root CA (las del sistema)
CONEXION="host=$HOST port=5432 user=postgres sslmode=verify-full sslrootcert=system"

for sufijo in "" "_staging"; do
  psql "$CONEXION dbname=postgres" -v ON_ERROR_STOP=1 -v app="gastos$sufijo" -v est="estadisticas$sufijo" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN CREATEROLE', :'app') WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'app') \gexec
SELECT format('CREATE ROLE %I LOGIN', :'est') WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'est') \gexec
SELECT format('GRANT rds_iam TO %I WITH ADMIN OPTION', :'app') \gexec
SELECT format('GRANT rds_iam TO %I', :'est') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'app', :'app') WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'app') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'est', :'est') WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'est') \gexec
-- Por defecto cualquiera puede CONECTARSE a cualquier base de datos: solo su dueño (y los roles que él dé)
SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', :'app') \gexec
SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', :'est') \gexec
SQL
  # pgvector (módulo 100): la extensión la crea el administrador; la migración 0004 solo comprueba que esté
  psql "$CONEXION dbname=gastos$sufijo" -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION IF NOT EXISTS vector'
  echo "✅ gastos$sufijo y estadisticas$sufijo"
done
echo "Host para infra/entornos/*.env: $HOST"
