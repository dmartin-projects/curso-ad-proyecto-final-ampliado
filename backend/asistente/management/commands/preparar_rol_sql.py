# asistente/management/commands/preparar_rol_sql.py — el login del rol del text-to-SQL (módulo 101)
"""manage.py preparar_rol_sql — tras migrate. El rol lo crea la migración SIN login: una contraseña no va en una
migración (quedaría en el repositorio y en cada base de datos).

- Con IAM (DB_IAM, Aurora, módulo 86): no hay contraseña. El rol entra con un token, como la app, y para eso
  necesita el rol `rds_iam` de Aurora. Quién puede entrar lo decide entonces la política de IAM (rds-db:connect).
- Con contraseña (ASISTENTE_SQL_PASSWORD, un PostgreSQL propio: desarrollo, tests, E2E): rotarla es cambiar la
  variable y volver a ejecutar esto.

El usuario de la app necesita CREATEROLE (o ser el dueño del rol) para cambiarle el login, y con IAM, poder dar
`rds_iam` (GRANT rds_iam TO gastos WITH ADMIN OPTION, en el script que prepara Aurora: §9)."""

import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from psycopg import sql

from asistente.infrastructure.sql.consultas_sql_postgres import _datos_de_conexion


class Command(BaseCommand):
    help = "Da LOGIN al rol de PostgreSQL del text-to-SQL del asistente (con contraseña o con IAM)."

    def add_arguments(self, parser):
        parser.add_argument("--si-hay", action="store_true", help="Sin contraseña ni IAM, no hacer nada (despliegue)")

    def handle(self, *args, **o):
        if not settings.DB_IAM and not settings.ASISTENTE_SQL_PASSWORD:
            if o["si_hay"]:
                self.stdout.write("Sin ASISTENTE_SQL_PASSWORD: el text-to-SQL, apagado.")
                return
            raise CommandError("Sin ASISTENTE_SQL_PASSWORD: el rol se queda sin login (y consultar_sql, apagada).")
        conexion = connections["default"]
        conexion.ensure_connection()
        usuario = sql.Identifier(settings.ASISTENTE_SQL_USUARIO)
        with conexion.cursor() as c:
            if settings.DB_IAM:
                # Sin PASSWORD NULL, una contraseña de antes seguiría valiendo junto al token
                c.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD NULL CONNECTION LIMIT 10").format(usuario))
                c.execute(sql.SQL("GRANT rds_iam TO {}").format(usuario))
            else:
                # El HASH (SCRAM-SHA-256), calculado aquí con libpq (PQencryptPasswordConn), y no la contraseña: el
                # texto de la sentencia acaba en el log de PostgreSQL (log_statement, o si falla), en
                # pg_stat_activity mientras dura y en las trazas de OpenTelemetry (db.statement). Lo que viaja ahí no
                # sirve para entrar.
                verificador = conexion.connection.pgconn.encrypt_password(
                    settings.ASISTENTE_SQL_PASSWORD.encode(), settings.ASISTENTE_SQL_USUARIO.encode(), b"scram-sha-256"
                )
                c.execute(
                    sql.SQL("ALTER ROLE {} LOGIN PASSWORD {} CONNECTION LIMIT 10").format(
                        usuario, sql.Literal(verificador.decode())
                    )
                )
        # Y que entra: mirar que hay contraseña no basta (un REVOKE CONNECT, un rol que no se restauró con la copia,
        # una política de IAM sin rds-db:connect para este usuario). Mejor saberlo en el despliegue que en la primera
        # pregunta, con el modelo gastando sus llamadas en el error
        try:
            with psycopg.connect(**_datos_de_conexion()) as prueba:
                prueba.execute("SELECT 1")
        except psycopg.OperationalError as e:
            raise CommandError(f"El rol {settings.ASISTENTE_SQL_USUARIO} no puede conectarse: {e}") from e
        forma = "IAM" if settings.DB_IAM else "contraseña"
        self.stdout.write(
            f"Rol {settings.ASISTENTE_SQL_USUARIO}: con login por {forma} (máximo 10 conexiones), y conecta."
        )
