#!/usr/bin/env bash
# infra/kafka/arrancar.sh — el entrypoint del broker de Kafka (módulo 121), delante del de la imagen apache/kafka.
#
# 1. El keystore PEM: Kafka quiere la clave (PKCS#8) y el certificado en UN archivo; crear.py los deja en dos
#    (/run/tls/tls.key y tls.crt, de solo lectura). Se juntan en /opt/kafka/config/tls/, 0600, al arrancar: un
#    certificado rotado entra al recrear el contenedor.
# 2. operador.properties: para operar DESDE DENTRO del contenedor (kafka-topics.sh, kafka-acls.sh…) por el listener
#    BROKER, con mTLS y el certificado del propio broker (User:kafka). Sin contraseñas en ningún archivo: quien puede
#    hacer `docker compose exec kafka` ya puede leer la clave del broker.
# 3. El primer arranque (volumen sin formatear): formatear con el usuario SCRAM del administrador (KIP-900,
#    `kafka-storage format --add-scram`). Es la única credencial que no puede crear nadie conectado: para conectar
#    hace falta una. Los demás usuarios y las ACLs los crea el administrador (infra/kafka/aprovisionar.py). La imagen
#    formatea sola, pero sin --add-scram: con el volumen ya formateado aquí, ella solo comprueba que lo está.
# Después, ADMIN_CONTRASENA desaparece del entorno y sigue el arranque de la imagen (/etc/kafka/docker/run).
set -euo pipefail
: "${ADMIN_CONTRASENA:?Falta ADMIN_CONTRASENA (la del usuario admin de Kafka): uv run infra/kafka/aprovisionar.py desarrollo}"
for archivo in ca.crt tls.crt tls.key; do
  [[ -r /run/tls/$archivo ]] || { echo "❌ Falta /run/tls/$archivo (el certificado del broker, infra/ca/crear.py)" >&2; exit 1; }
done

PROPIO=/opt/kafka/config/tls
umask 077
mkdir -p "$PROPIO"
cat /run/tls/tls.key /run/tls/tls.crt > "$PROPIO/keystore.pem"
cat > "$PROPIO/operador.properties" <<EOF
security.protocol=SSL
ssl.keystore.type=PEM
ssl.keystore.location=$PROPIO/keystore.pem
ssl.truststore.type=PEM
ssl.truststore.location=/run/tls/ca.crt
ssl.enabled.protocols=TLSv1.3
EOF

if [[ ! -f "${KAFKA_LOG_DIRS:?}/meta.properties" ]]; then
  echo "===> Primer arranque: formateando con el usuario SCRAM admin"
  [[ $ADMIN_CONTRASENA =~ ^[A-Za-z0-9_-]{24,}$ ]] || { echo "❌ ADMIN_CONTRASENA: al menos 24 caracteres [A-Za-z0-9_-]" >&2; exit 1; }
  minimo=$(mktemp)
  # Lo justo para formatear (la configuración entera la escribe después la imagen)
  cat > "$minimo" <<EOF
process.roles=$KAFKA_PROCESS_ROLES
node.id=$KAFKA_NODE_ID
controller.quorum.voters=$KAFKA_CONTROLLER_QUORUM_VOTERS
controller.listener.names=$KAFKA_CONTROLLER_LISTENER_NAMES
listeners=$KAFKA_LISTENERS
listener.security.protocol.map=$KAFKA_LISTENER_SECURITY_PROTOCOL_MAP
inter.broker.listener.name=$KAFKA_INTER_BROKER_LISTENER_NAME
log.dirs=$KAFKA_LOG_DIRS
EOF
  /opt/kafka/bin/kafka-storage.sh format --cluster-id "${CLUSTER_ID:?}" --config "$minimo" \
    --add-scram "SCRAM-SHA-512=[name=admin,password=$ADMIN_CONTRASENA,iterations=8192]" >/dev/null
  rm -f "$minimo"
fi
unset ADMIN_CONTRASENA
exec /etc/kafka/docker/run
