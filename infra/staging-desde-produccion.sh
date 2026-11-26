#!/usr/bin/env bash
# infra/staging-desde-produccion.sh — staging con los datos de producción, anonimizados (módulo 86, ejercicio 2).
# En la EC2:  /opt/gastos/staging/infra/staging-desde-produccion.sh
# Staging se queda SIN sus datos actuales. Producción solo se lee (pg_dump no bloquea a nadie).
# Las dos bases de datos están en Aurora (mismo clúster): pg_dump y pg_restore en un contenedor de PostgreSQL 17,
# cada uno con el token de IAM de SU usuario (el rol de la máquina puede pedir los dos).
set -euo pipefail
cd "$(dirname "$0")/.."                           # /opt/gastos/staging
grep -qx 'ENTORNO=staging' .env || { echo "❌ Esto se ejecuta en el directorio de STAGING"; exit 1; }
valor() { grep -E "^$1=" "$2" | tail -n 1 | cut -d= -f2- | sed -E 's/[[:space:]]+#.*$//; s/^"(.*)"$/\1/'; }
HOST=$(valor DB_HOST .env)
REGION=$(valor AWS_REGION .env)
token() { aws rds generate-db-auth-token --region "$REGION" --hostname "$HOST" --port 5432 --username "$1"; }
PG() { # $1 = usuario (y base de datos, que se llama igual); el resto, la orden
  local usuario=$1; shift
  docker run --rm -i -e PGPASSWORD="$(token "$usuario")" postgres:17 "$@" \
    --dbname="host=$HOST port=5432 user=$usuario dbname=$usuario sslmode=verify-full sslrootcert=system"
}
COPIA=$(mktemp /tmp/staging-desde-produccion.XXXXXX)
trap 'rm -f "$COPIA"' EXIT
APP="web worker worker-ocr worker-asistente beat tasks-worker relay estadisticas-api estadisticas-consumidor"

echo "▶ Copia de producción"
# Sin dueños ni permisos: en staging los roles se llaman distinto (gastos_staging, gastos_staging_asistente_sql)
PG gastos pg_dump --format=custom --no-owner --no-privileges > "$COPIA"
echo "▶ Staging, parado y restaurado"
# shellcheck disable=SC2086
docker compose stop $APP
PG gastos_staging pg_restore --clean --if-exists --no-owner --no-privileges < "$COPIA"
docker compose run --rm migrate                   # staging puede ir por delante de producción
# El rol del text-to-SQL de staging, con sus ajustes. Las políticas de RLS de la copia nombran al rol de
# PRODUCCIÓN: el de staging no ve filas (falla cerrado). En staging el text-to-SQL está apagado (staging.env)
docker compose run --rm web python manage.py rehacer_rol_sql
docker compose run --rm web python manage.py anonimizar --si
echo "▶ Kafka de staging: los topics viejos tienen movimientos que ya no existen"
# Módulo 121: desde dentro del broker, por su listener BROKER y con su certificado (sin contraseñas: arrancar.sh)
K="docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9094 --command-config /opt/kafka/config/tls/operador.properties"
for topic in gastos.movimientos gastos.membresias; do
  $K --delete --if-exists --topic "$topic"
done
until ! $K --list | grep -qx 'gastos.movimientos\|gastos.membresias'; do sleep 1; done  # el borrado es asíncrono
docker compose run --rm kafka-admin
docker compose run --rm estadisticas-api python -m estadisticas.reconstruir --si
echo "▶ Arriba, y los eventos de lo que ahora hay"
# shellcheck disable=SC2086
docker compose up -d --no-deps $APP
docker compose exec -T web python manage.py publicar_estado
echo "✅ Staging con los datos de producción (anonimizados). Todos entran con STAGING_PASSWORD."
