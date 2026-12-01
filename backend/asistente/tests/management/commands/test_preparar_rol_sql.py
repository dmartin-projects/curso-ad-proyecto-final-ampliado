"""preparar_rol_sql (módulo 101): la contraseña no viaja en la sentencia, viaja su verificador SCRAM."""

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import connection

pytestmark = pytest.mark.django_db


@pytest.mark.django_db(transaction=True)  # la prueba de login es otra conexión: solo ve el ALTER ROLE confirmado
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


@pytest.fixture
def sin_connect_para_public():
    """Lo que hace estadisticas-bd en producción (módulo 85). Fuera de la transacción del test: la conexión del rol es
    otra y solo ve lo confirmado."""
    with connection.cursor() as c:
        c.execute(f'REVOKE CONNECT ON DATABASE "{connection.settings_dict["NAME"]}" FROM PUBLIC')
    yield
    with connection.cursor() as c:
        c.execute(f'GRANT CONNECT ON DATABASE "{connection.settings_dict["NAME"]}" TO PUBLIC')
        c.execute(f'GRANT CONNECT ON DATABASE "{connection.settings_dict["NAME"]}" TO {settings.ASISTENTE_SQL_USUARIO}')


@pytest.mark.django_db(transaction=True)
def test_sin_connect_para_public_el_rol_entra_por_su_grant_y_si_no_lo_dice(sin_connect_para_public):
    call_command("preparar_rol_sql", verbosity=0)  # la migración 0005 le da CONNECT al rol

    with connection.cursor() as c:
        c.execute(
            f'REVOKE CONNECT ON DATABASE "{connection.settings_dict["NAME"]}" FROM {settings.ASISTENTE_SQL_USUARIO}'
        )
    with pytest.raises(CommandError, match="no puede conectarse"):
        call_command("preparar_rol_sql", verbosity=0)


@pytest.fixture
def rol_rds_iam():
    """El rol que Aurora trae de serie; en el PostgreSQL de los tests hay que crearlo (dentro de la transacción)."""
    with connection.cursor() as c:
        c.execute(
            "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rds_iam') THEN CREATE ROLE rds_iam; END IF; END $$"
        )


def test_con_iam_el_rol_entra_sin_contrasena_y_con_un_token(settings, mocker, rol_rds_iam):
    """Módulo 86: en Aurora no hay contraseñas. El rol queda con LOGIN, sin contraseña y en rds_iam, y la prueba de
    conexión del final usa un token de IAM y TLS verificado."""
    settings.DB_IAM = True
    settings.ASISTENTE_SQL_PASSWORD = ""
    mocker.patch("asistente.infrastructure.sql.consultas_sql_postgres.token_de_iam", return_value="token-firmado")
    conectar = mocker.patch("asistente.management.commands.preparar_rol_sql.psycopg.connect")

    call_command("preparar_rol_sql", "--si-hay", verbosity=0)  # con IAM, --si-hay no lo apaga

    datos = conectar.call_args.kwargs
    assert datos["password"] == "token-firmado" and datos["user"] == settings.ASISTENTE_SQL_USUARIO
    assert datos["sslmode"] == "verify-full"
    with connection.cursor() as c:
        c.execute(
            "select rolcanlogin, rolpassword is null, pg_has_role(rolname, 'rds_iam', 'member') "
            "from pg_authid where rolname = %s",
            [settings.ASISTENTE_SQL_USUARIO],
        )
        assert c.fetchone() == (True, True, True)
