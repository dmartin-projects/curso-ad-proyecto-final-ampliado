# oauth/domain/enums/scope.py — lo que una aplicación puede pedir (módulos 90 y 119)
#
# Un scope limita lo que una aplicación puede hacer EN NOMBRE de un usuario. No da permisos: el rol del usuario en
# el hogar sigue mandando. Lo que la aplicación puede hacer es la intersección de los dos (Actor.limitado_a).
from enum import StrEnum


class Scope(StrEnum):
    # OpenID Connect: la identidad del usuario (el ID token y /userinfo)
    OPENID = "openid"
    PROFILE = "profile"  # nombre, idioma y zona horaria
    EMAIL = "email"
    # La API de Gastos, en nombre del usuario
    GASTOS_LEER = "gastos:leer"
    GASTOS_ESCRIBIR = "gastos:escribir"
    # Un servicio, en su propio nombre (client credentials): no hay usuario detrás
    OPERACIONES_LEER = "operaciones:leer"
    # Módulo 119: Django (gastos-backend) llamando a los otros servicios de Gastos. Cada uno, para UNA audiencia
    MAQUETADOR_MAQUETAR = "maquetador:maquetar"  # pedir un PDF al maquetador (gRPC)
    ESTADISTICAS_INFORMES = "estadisticas:informes"  # leer el resumen del informe de un hogar en estadísticas
    # Ejercicios del 119
    ESTADISTICAS_PURGAR = "estadisticas:purgar"  # 1: borrar la proyección de un hogar (alto riesgo: introspección)
    INTROSPECTION = "introspection"  # 1: un resource server que pregunta si un token sigue vivo (RFC 7662)
    TICKETS_LEER = "tickets:leer"  # 3: la Lambda de los tickets, con client credentials en vez de HMAC
    # Ejercicio 1 del 121: el relay ante Kafka con SASL/OAUTHBEARER (audiencia https://kafka.gastos.internal)
    KAFKA_PRODUCIR = "kafka:producir"
