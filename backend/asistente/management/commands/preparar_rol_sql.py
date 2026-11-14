# asistente/management/commands/preparar_rol_sql.py — la contraseña del rol del text-to-SQL (módulo 101)
"""manage.py preparar_rol_sql — tras migrate, con ASISTENTE_SQL_PASSWORD en el entorno. El rol lo crea la migración
SIN login: una contraseña no va en una migración (quedaría en el repositorio y en cada base de datos). Rotarla es
cambiar la variable y volver a ejecutar esto.

El usuario de la app necesita CREATEROLE (o ser el dueño del rol) para cambiarle la contraseña."""

import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from psycopg import sql

from asistente.infrastructure.sql.consultas_sql_postgres import _datos_de_conexion


class Command(BaseCommand):
    help = "Da LOGIN y contraseña al rol de PostgreSQL del text-to-SQL del asistente."

    def add_arguments(self, parser):
        parser.add_argument("--si-hay", action="store_true", help="Sin contraseña, no hacer nada (en el despliegue)")

    def handle(self, *args, **o):
        if not settings.ASISTENTE_SQL_PASSWORD and o["si_hay"]:
            self.stdout.write("Sin ASISTENTE_SQL_PASSWORD: el text-to-SQL, apagado.")
            return
        if not settings.ASISTENTE_SQL_PASSWORD:
            raise CommandError("Sin ASISTENTE_SQL_PASSWORD: el rol se queda sin login (y consultar_sql, apagada).")
        conexion = connections["default"]
        conexion.ensure_connection()
        usuario = settings.ASISTENTE_SQL_USUARIO
        # El HASH (SCRAM-SHA-256), calculado aquí con libpq (PQencryptPasswordConn), y no la contraseña: el texto de
        # la sentencia acaba en el log de PostgreSQL (log_statement, o si falla), en pg_stat_activity mientras dura
        # y en las trazas de OpenTelemetry (db.statement). Lo que viaja ahí no sirve para entrar.
        verificador = conexion.connection.pgconn.encrypt_password(
            settings.ASISTENTE_SQL_PASSWORD.encode(), usuario.encode(), b"scram-sha-256"
        )
        with conexion.cursor() as c:
            c.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {} CONNECTION LIMIT 10").format(
                    sql.Identifier(usuario), sql.Literal(verificador.decode())
                )
            )
        # Y que entra: mirar que hay contraseña no basta (un REVOKE CONNECT, un rol que no se restauró con la copia).
        # Mejor saberlo en el despliegue que en la primera pregunta, con el modelo gastando sus llamadas en el error
        try:
            with psycopg.connect(**_datos_de_conexion()) as prueba:
                prueba.execute("SELECT 1")
        except psycopg.OperationalError as e:
            raise CommandError(f"El rol {usuario} no puede conectarse: {e}") from e
        self.stdout.write(f"Rol {usuario}: con login (máximo 10 conexiones), y conecta.")
