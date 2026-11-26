# eventos/domain/enums/destino.py — a qué broker va cada mensaje del outbox (módulo 122)
from enum import StrEnum


class Destino(StrEnum):
    """Un outbox y un relay, dos brokers. Los eventos (pub/sub: quien quiera escucharlos) van a Kafka; los comandos (un
    encargo para UN servicio, que contesta) van a RabbitMQ. El relay publica cada destino por separado: si uno está
    caído, el otro sigue saliendo."""

    KAFKA = "kafka"
    RABBITMQ = "rabbitmq"
