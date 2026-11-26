#!/usr/bin/env bash
# infra/desplegar.sh — se ejecuta EN el servidor, en el directorio de un entorno (módulos 66, 83 y 86):
#   cd /opt/gastos/staging    && VERSION=sha-1a2b3c4 ./infra/desplegar.sh
#   cd /opt/gastos/produccion && VERSION=v1.4.0      ./infra/desplegar.sh
# Qué entorno es lo dice su .env (ENTORNO, COMPOSE_PROJECT_NAME, API_HOST…), que acaba de montar
# infra/aws/desplegar-desde-ssm.sh con infra/entornos/<entorno>.env y los secretos de SSM.
set -euo pipefail
cd "$(dirname "$0")/.."                         # /opt/gastos/<entorno>
NUEVA="${VERSION:?Indica la versión: VERSION=v1.4.0 $0}"
# La versión viene del nombre de una tag (o del commit): solo con el formato esperado, que acaba en el .env,
# en un sed y en el nombre de la imagen
[[ $NUEVA =~ ^(v?[0-9]+\.[0-9]+\.[0-9]+|sha-[0-9a-f]{7})$ ]] || { echo "❌ Versión no válida: '$NUEVA'"; exit 1; }

# Del .env, solo lo que necesita el script (sin "source": un valor con espacios lo rompería)
valor() { grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- | sed -E 's/[[:space:]]+#.*$//; s/^"(.*)"$/\1/'; }
ENTORNO=$(valor ENTORNO)
API_HOST=$(valor API_HOST)
case "$ENTORNO" in produccion | staging) ;; *) echo "❌ ENTORNO desconocido en .env: '$ENTORNO'"; exit 1 ;; esac

export VERSION="${NUEVA#v}"                     # v1.4.0 → 1.4.0 (la etiqueta de la imagen)
COMPOSE="docker compose"                        # COMPOSE_FILE y COMPOSE_PROJECT_NAME, del .env
# La puerta, con SU directorio y SU nombre: si no, se aplicarían el .env y el COMPOSE_PROJECT_NAME de este entorno
EDGE="docker compose --project-directory ../edge -p gastos-edge -f ../edge/compose.edge.yaml"
SERVICIOS="web worker worker-ocr worker-asistente beat tasks-worker relay informes-respuestas estadisticas-api estadisticas-consumidor estadisticas-interno maquetador maquetador-cola"  # 107: worker-asistente; 120: estadisticas-interno y maquetador; 122: informes-respuestas y maquetador-cola

echo "▶ $ENTORNO: desplegando $VERSION"
ANTERIOR=$(cat .version-actual 2>/dev/null || true)  # vacío en el primer despliegue: no hay a qué volver

# ── 1. La puerta (Caddy, compartida): registrar este entorno y que esté arriba ──
docker network inspect gastos-edge >/dev/null 2>&1 || docker network create gastos-edge
mkdir -p ../edge/caddy/entornos
cp compose.edge.yaml ../edge/compose.edge.yaml
cp infra/Caddyfile ../edge/caddy/Caddyfile
# Su sitio en Caddy: un archivo por entorno, con el secreto de Vercel (solo legible por este usuario)
(
  umask 077
  # Ejercicio 4: durante una rotación valen el nuevo y el anterior (ORIGEN_SECRETO_ANTERIOR), hasta que Vercel tenga el nuevo
  SECRETO=$(valor ORIGEN_SECRETO)
  # Vacío, Caddy dejaría pasar la cabecera vacía (o un valor por defecto conocido): la API, abierta sin Vercel
  [ -n "$SECRETO" ] || { echo "❌ ORIGEN_SECRETO vacío en el .env de $ENTORNO: no se despliega" >&2; exit 1; }
  ANTERIOR_SECRETO=$(valor ORIGEN_SECRETO_ANTERIOR || true) # si no está, grep falla: con set -e, el script pararía
  printf '# Generado por desplegar.sh (%s): no lo edites\n%s {\n\timport api web-%s:8000 estadisticas-%s:8000 %s %s\n}\n' \
    "$ENTORNO" "$API_HOST" "$ENTORNO" "$ENTORNO" "$SECRETO" "${ANTERIOR_SECRETO:-$SECRETO}" > "../edge/caddy/entornos/$ENTORNO.caddy"
)
printf 'ACME_EMAIL=%s\nSECURE_HSTS_SECONDS=%s\n' "$(valor ACME_EMAIL)" "$(valor SECURE_HSTS_SECONDS)" > ../edge/.env
$EDGE up -d --quiet-pull                        # crea Caddy si no existe (no lo recrea si nada cambió)
$EDGE exec -T caddy caddy reload --config /etc/caddy/Caddyfile   # el sitio nuevo o cambiado, sin cortes

# ── 2. El entorno (módulos 83-85) ──
$COMPOSE pull --quiet
$COMPOSE up -d --wait redis rabbitmq collector kafka  # collector: módulo 84; kafka: módulo 85. La BD es Aurora (fuera)
# Módulo 122: las definiciones de RabbitMQ otra vez (desplegar-desde-ssm.sh acaba de escribirlas): una contraseña o un
# permiso cambiado vale ya, sin reiniciar el broker ni cortar las conexiones abiertas
$COMPOSE exec -T rabbitmq rabbitmqctl import_definitions /etc/rabbitmq/definitions.json
$COMPOSE run --rm migrate                      # con el código NUEVO, mientras sirve el viejo
$COMPOSE run --rm kafka-admin                  # módulos 85 y 121: usuarios SCRAM, ACLs y topics (idempotente)
infra/kafka/cuotas.sh                          # ejercicio 3 del 121: las cuotas por usuario (idempotente)
$COMPOSE run --rm estadisticas-migrate         # módulo 85: migraciones de Alembic (su BD: preparar-aurora.sh)
# --no-deps: migrate ya se ejecutó. Y || : si algo no arranca, con set -e el script terminaría AQUÍ, sin
# volver atrás; quien decide es la comprobación de salud de abajo.
# shellcheck disable=SC2086
$COMPOSE up -d --no-deps --remove-orphans $SERVICIOS || echo "⚠️  docker compose up terminó con error"
# Ejercicio 3 del 120: los servicios con la etiqueta gastos.imds=bloqueado (el maquetador), sin el IMDS (y sin las
# credenciales del rol de la máquina). Sus IP acaban de cambiar: la regla se rehace aquí
sudo infra/aws/bloquear-imds.sh "$(valor COMPOSE_PROJECT_NAME | cut -d' ' -f1)" || echo "⚠️  no se pudo bloquear el IMDS"

# ── 3. ¿Responde a través de Caddy, con su certificado? ──
# --resolve: a este mismo servidor, sin depender del DNS (ni de que la máquina se alcance a sí misma por su IP pública)
echo "▶ Comprobando salud en https://$API_HOST …"
for _ in $(seq 1 30); do
  if curl -fsS --resolve "$API_HOST:443:127.0.0.1" "https://$API_HOST/health/ready/" >/dev/null; then
    echo "$VERSION" > .version-actual
    # y en .env: cualquier "docker compose …" que se lance después a mano usará ESTA versión
    sed -i "s/^VERSION=.*/VERSION=$VERSION/" .env
    grep -q '^VERSION=' .env || echo "VERSION=$VERSION" >> .env
    docker image prune -f >/dev/null
    echo "✅ $ENTORNO: $VERSION desplegada"
    exit 0
  fi
  sleep 2
done

if [[ -z $ANTERIOR ]]; then  # "latest" sería la imagen recién publicada: la misma que no responde
  echo "❌ $ENTORNO: la versión $VERSION no responde, y es el primer despliegue: no hay versión anterior. Mira los logs."
  exit 1
fi
echo "❌ $ENTORNO: la versión $VERSION no responde: volviendo a $ANTERIOR"
# shellcheck disable=SC2086
VERSION=$ANTERIOR $COMPOSE up -d --no-deps $SERVICIOS
sed -i "s/^VERSION=.*/VERSION=$ANTERIOR/" .env
exit 1
