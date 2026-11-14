"""rehacer_rol_sql (módulo 101): lo que pg_dump no guarda del rol del text-to-SQL, otra vez."""

import re
from pathlib import Path

import pytest
from django.core.management import call_command
from django.db import connection

from asistente.management.commands.rehacer_rol_sql import ROL

pytestmark = pytest.mark.django_db
MIGRACIONES = Path(__file__).parents[3] / "migrations"


def ajustes() -> set[str]:
    with connection.cursor() as c:
        c.execute("select unnest(rolconfig) from pg_roles where rolname = %s", [ROL])
        return {fila[0] for fila in c.fetchall()}


def test_sin_ajustes_del_rol_los_vuelve_a_poner_y_dos_veces_da_igual():
    with connection.cursor() as c:
        c.execute(f"ALTER ROLE {ROL} RESET ALL")
    assert ajustes() == set()

    call_command("rehacer_rol_sql", verbosity=0)
    call_command("rehacer_rol_sql", verbosity=0)

    assert ajustes() == {
        "search_path=asistente_sql",
        "default_transaction_read_only=on",
        "statement_timeout=10s",
        "idle_in_transaction_session_timeout=15s",
    }
    with connection.cursor() as c:
        c.execute("select has_database_privilege(%s, current_database(), 'CONNECT')", [ROL])
        assert c.fetchone()[0]


def test_cubre_todo_lo_del_cluster_que_hacen_las_migraciones():
    """Una migración nueva con un ALTER ROLE … SET o un permiso ON DATABASE tiene que estar también en el comando."""
    comando = (MIGRACIONES.parent / "management/commands/rehacer_rol_sql.py").read_text()
    for migracion in sorted(MIGRACIONES.glob("0*.py")):
        texto = migracion.read_text()
        if re.search(r"ALTER ROLE \{ROL\} SET|ON DATABASE", texto):
            assert migracion.stem in comando or "0005" in migracion.stem, migracion.name
