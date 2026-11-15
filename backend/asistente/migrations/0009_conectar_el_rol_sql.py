# El rol del text-to-SQL, con permiso para CONECTARSE a la base de datos de Django (revisión del módulo 101).
"""En producción, el servicio estadisticas-bd (módulo 85, infra/estadisticas-bd.sh) quita el CONNECT a PUBLIC en la
base de datos de Django: solo su dueño puede abrirla. En desarrollo y en los tests PUBLIC lo conserva y todo funciona;
en producción, sin esto, cada consulta del asistente daría "permission denied for database"."""

from django.conf import settings
from django.db import migrations

ROL = settings.ASISTENTE_SQL_USUARIO  # gastos_asistente_sql; en staging, otro (módulo 86)

ADELANTE = f"""
DO $$ BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO {ROL}', current_database());
END $$;
"""

ATRAS = f"""
DO $$ BEGIN
    EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM {ROL}', current_database());
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("asistente", "0008_limites_del_rol_sql")]

    operations = [migrations.RunSQL(ADELANTE, ATRAS)]
