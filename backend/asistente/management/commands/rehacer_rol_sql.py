# asistente/management/commands/rehacer_rol_sql.py — el rol del text-to-SQL en un PostgreSQL nuevo (módulo 101)
"""manage.py rehacer_rol_sql — ANTES de restaurar una copia en un servidor nuevo (docs/runbook.md). Idempotente.

pg_dump guarda lo que es de la base de datos (tablas, vistas, los GRANT y las políticas de RLS que nombran al rol),
pero no lo que es del cluster ni los permisos sobre la propia base de datos:

- el rol (CREATE ROLE) y sus ajustes (ALTER ROLE … SET): migraciones 0005 y 0006;
- CONNECT y TEMPORARY sobre la base de datos: migraciones 0005 (CONECTAR) y 0006.

Sin el rol, pg_restore no puede crear sus GRANT ni sus políticas: la RLS quedaría activada sin políticas (el rol no
vería nada: falla cerrado) y django_migrations diría que todo está aplicado, así que migrate no lo arreglaría.
Después de restaurar, preparar_rol_sql le da el login (lo hace el servicio migrate al desplegar)."""

from importlib import import_module

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

ROL = settings.ASISTENTE_SQL_USUARIO  # gastos_asistente_sql; en staging, gastos_staging_asistente_sql (§9)

DEL_CLUSTER = f"""
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROL}') THEN
        CREATE ROLE {ROL} NOLOGIN;
    END IF;
END $$;
ALTER ROLE {ROL} SET search_path = asistente_sql;
"""


class Command(BaseCommand):
    help = "Crea el rol del text-to-SQL y sus permisos sobre la base de datos (lo que pg_dump no guarda)."

    def handle(self, *args, **o):
        # Las de las migraciones, tal cual (son idempotentes): si una migración nueva añade otro ajuste del rol, se
        # añade aquí también (lo vigila test_rehacer_rol_sql)
        limites = import_module("asistente.migrations.0006_limites_del_rol_sql").ADELANTE
        conectar = import_module("asistente.migrations.0005_consultas_sql").CONECTAR
        with connection.cursor() as c:
            for sentencias in (DEL_CLUSTER, limites, conectar):
                c.execute(sentencias)
        self.stdout.write(f"Rol {ROL}: creado (sin login) y con sus ajustes. Ahora, pg_restore.")
