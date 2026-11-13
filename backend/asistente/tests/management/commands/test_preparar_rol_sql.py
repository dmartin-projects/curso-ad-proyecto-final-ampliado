"""preparar_rol_sql (módulo 101): la contraseña no viaja en la sentencia, viaja su verificador SCRAM."""

import pytest
from django.conf import settings
from django.core.management import call_command
from django.db import connection

pytestmark = pytest.mark.django_db


def test_la_sentencia_lleva_el_hash_scram_y_no_la_contrasena(mocker):
    sentencias = []
    original = connection.cursor

    def espiar():
        cursor = original()
        ejecutar = cursor.execute

        def execute(consulta, *args, **kwargs):
            sentencias.append(consulta.as_string(cursor.cursor) if hasattr(consulta, "as_string") else str(consulta))
            return ejecutar(consulta, *args, **kwargs)

        cursor.execute = execute
        return cursor

    mocker.patch.object(connection, "cursor", espiar)
    call_command("preparar_rol_sql", verbosity=0)
    (alter,) = [s for s in sentencias if "ALTER ROLE" in s]
    assert "SCRAM-SHA-256$" in alter and settings.ASISTENTE_SQL_PASSWORD not in alter
    with connection.cursor() as c:  # y PostgreSQL lo guarda como verificador SCRAM
        c.execute(
            "select starts_with(rolpassword, 'SCRAM-SHA-256$') from pg_authid where rolname = %s",
            [settings.ASISTENTE_SQL_USUARIO],
        )
        assert c.fetchone()[0]
