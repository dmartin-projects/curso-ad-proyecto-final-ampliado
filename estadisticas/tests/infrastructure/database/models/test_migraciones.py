"""Las tablas de los modelos y las migraciones de Alembic dicen lo mismo (módulo 89): lo de `alembic check`."""

import io
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from estadisticas.infrastructure.database.metadata import metadata
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import motor

ALEMBIC_INI = str(Path(__file__).parents[4] / "alembic.ini")


def test_no_hay_cambios_sin_migracion():
    with motor().connect() as c:  # la base de datos de los tests, migrada con `alembic upgrade head` (conftest)
        assert compare_metadata(MigrationContext.configure(c), metadata) == []


def test_las_migraciones_van_en_el_orden_de_los_modulos():
    """La 0003 es la del 89 (versiones_borradas) y no necesita nada del 92 (sesiones_cerradas, la 0004)."""
    sql = io.StringIO()  # `alembic upgrade 0002:0003 --sql`: el SQL de la 0003, sin conectarse
    command.upgrade(Config(ALEMBIC_INI, output_buffer=sql), "0002:0003", sql=True)
    assert "CREATE TABLE versiones_borradas" in sql.getvalue()
    assert "sesiones_cerradas" not in sql.getvalue()
