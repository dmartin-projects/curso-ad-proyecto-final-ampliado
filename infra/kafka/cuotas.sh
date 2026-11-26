#!/usr/bin/env bash
# infra/kafka/cuotas.sh — ejercicio 3 del módulo 121: cuotas por usuario, para que un cliente no sature el broker.
#   infra/kafka/cuotas.sh                              # las de la tabla (desplegar.sh, después de kafka-admin)
#   infra/kafka/cuotas.sh USUARIO consumer_byte_rate=262144,request_percentage=10        # una (los tests)
#   infra/kafka/cuotas.sh USUARIO -consumer_byte_rate                                    # quitarla
#   KAFKA_EXEC="docker exec -i <contenedor>" infra/kafka/cuotas.sh …                     # otro broker
#
# Kafka no rechaza a quien se pasa: lo FRENA. El broker calcula cuánto se ha pasado en la ventana y retrasa su
# respuesta (throttle_time_ms), y el cliente espera antes de la siguiente petición. Tres límites, por principal:
#   consumer_byte_rate / producer_byte_rate   bytes por segundo leídos / escritos
#   request_percentage                         % del tiempo de los hilos del broker (red + E/S) que puede ocupar
# Una reconstrucción de estadísticas (leer los topics compactados desde el principio) es la que más lee: con su cuota,
# va más despacio, pero el relay y el resto siguen teniendo broker.
#
# Con kafka-configs.sh, dentro del broker y con su certificado (operador.properties, infra/kafka/arrancar.sh):
# confluent-kafka 2.16 no tiene AlterClientQuotas. Cada --alter deja el valor dado (repetirlo no cambia nada).
set -euo pipefail
read -r -a EXEC <<<"${KAFKA_EXEC:-docker compose exec -T kafka}"
OPERADOR=(--bootstrap-server kafka:9094 --command-config /opt/kafka/config/tls/operador.properties)

cuota() { # usuario (o * para el de por defecto) y config
  local entidad=(--entity-name "$1")
  [[ $1 == "*" ]] && entidad=(--entity-default)
  local cambio=(--add-config "$2")
  [[ $2 == -* ]] && cambio=(--delete-config "${2#-}")
  "${EXEC[@]}" /opt/kafka/bin/kafka-configs.sh "${OPERADOR[@]}" --alter --entity-type users "${entidad[@]}" "${cambio[@]}" >/dev/null
  echo "cuota $1: $2"
}

if (($# == 2)); then
  cuota "$1" "$2"
  exit 0
fi
(($# == 0)) || { echo "Uso: $0 [USUARIO CONFIG]" >&2; exit 1; }

MIB=1048576
# Cada usuario y su pareja -b (la de las rotaciones, ejercicio 2)
for u in estadisticas estadisticas-b; do cuota "$u" "consumer_byte_rate=$((2 * MIB)),request_percentage=25"; done
for u in gastos-relay gastos-relay-b; do cuota "$u" "producer_byte_rate=$((2 * MIB)),request_percentage=25"; done
cuota kafka-ui "consumer_byte_rate=$((MIB / 2)),request_percentage=10" # solo en desarrollo
# Y para cualquier otro principal (uno nuevo, el de un test, el admin): un tope generoso, por si acaso
cuota "*" "consumer_byte_rate=$((4 * MIB)),producer_byte_rate=$((4 * MIB)),request_percentage=50"
