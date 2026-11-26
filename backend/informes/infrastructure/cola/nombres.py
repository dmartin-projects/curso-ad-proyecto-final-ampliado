# informes/infrastructure/cola/nombres.py — los nombres del canal del maquetador en RabbitMQ (módulo 122)
#
# Los mismos que infra/rabbitmq/definitions.json (un test lo comprueba) y que contratos/asyncapi/maquetador.yaml.
VHOST = "/servicios"
EXCHANGE_ENCARGOS = "maquetador.encargos"  # direct; lo escribe el relay (gastos-comandos)
CLAVE_ENCARGOS = "maquetador.encargos"
COLA_RESPUESTAS = "gastos.informes.respuestas"  # el reply_to: una cola DURADERA de Django
COLA_RESPUESTAS_DLQ = "gastos.informes.respuestas.dlq"
MAQUETADOR = "maquetador"  # el user_id que tiene que traer una respuesta (lo comprueba RabbitMQ al publicar)
VERSION_DEL_ESQUEMA = "1"  # cabecera x-version-esquema
