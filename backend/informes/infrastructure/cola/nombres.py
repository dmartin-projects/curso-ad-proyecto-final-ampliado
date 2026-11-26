# informes/infrastructure/cola/nombres.py — los nombres del canal del maquetador en RabbitMQ (módulo 122)
#
# Los mismos que infra/rabbitmq/definitions.json (un test lo comprueba) y que contratos/asyncapi/maquetador.yaml.
VHOST = "/servicios"
EXCHANGE_ENCARGOS = "maquetador.encargos"  # direct; lo escribe el relay (gastos-comandos)
CLAVE_ENCARGOS = "maquetador.encargos"
COLA_RESPUESTAS = "gastos.informes.respuestas"  # el reply_to: una cola DURADERA de Django
COLA_RESPUESTAS_DLQ = "gastos.informes.respuestas.dlq"
MAQUETADOR = "maquetador"  # el user_id que tiene que traer una respuesta (lo comprueba RabbitMQ al publicar)
# Cabecera x-version-esquema. Ejercicio 3: la 2 lleva la caducidad en el cuerpo (atender_antes_de). Se publica la 2 solo
# cuando el maquetador ya entiende las dos (se despliega antes el consumidor)
VERSION_DEL_ESQUEMA = "2"
