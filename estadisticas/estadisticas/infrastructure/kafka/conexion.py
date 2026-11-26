# estadisticas/infrastructure/kafka/conexion.py — cómo se conecta el servicio a Kafka (módulo 121)
#
# La usan todos sus clientes: el consumidor, la DLQ, reintentar, reconstruir y la métrica del retraso. SASL_SSL: el
# broker se identifica con su certificado de la CA interna (solo esa CA, y su nombre comprobado) y el servicio, con su
# usuario SCRAM-SHA-512. Sin credenciales o sin la CA, no hay cliente: el proceso no arranca.
from estadisticas.ajustes import Ajustes


class KafkaSinConfigurar(RuntimeError):
    """Faltan las credenciales de Kafka o la CA: el servicio no se conecta en claro ni sin identidad."""


def config_kafka(a: Ajustes) -> dict:
    contrasena = a.kafka_contrasena.get_secret_value()
    if not a.kafka_usuario or not contrasena:
        raise KafkaSinConfigurar(
            "Faltan KAFKA_USUARIO y KAFKA_CONTRASENA (en desarrollo, uv run infra/kafka/aprovisionar.py desarrollo)"
        )
    if a.kafka_ca is None or not a.kafka_ca.is_file():
        raise KafkaSinConfigurar(f"KAFKA_CA={a.kafka_ca}: hace falta el certificado de la CA interna (módulo 120)")
    return {
        "bootstrap.servers": a.kafka_bootstrap_servers,
        "security.protocol": "SASL_SSL",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": a.kafka_usuario,
        "sasl.password": contrasena,
        "ssl.ca.location": str(a.kafka_ca),  # solo nuestra CA, no las del sistema
        "ssl.endpoint.identification.algorithm": "https",  # el nombre del broker, en el SAN de su certificado
        "client.id": "estadisticas",
    }
