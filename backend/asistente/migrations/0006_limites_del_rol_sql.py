# Ejercicio 1 del 101: límites en el PROPIO rol, que una consulta no puede quitar saliéndose de su transacción.
"""La transacción de cada consulta es de solo lectura y con statement_timeout (consultas_sql_postgres.py), pero son
ajustes de ESA transacción: un COMMIT colado (el protocolo extendido ya lo impide) los quitaría. Los del rol se aplican a
cada conexión nueva del rol, también fuera de cualquier transacción:

- default_transaction_read_only: toda transacción empieza siendo de solo lectura;
- statement_timeout: un techo (10 s) por encima del de cada consulta (ASISTENTE_SQL_SEGUNDOS);
- idle_in_transaction_session_timeout: una conexión que abre una transacción y se queda quieta no retiene nada;
- sin TEMPORARY en la base de datos (PUBLIC lo tiene por defecto): ni tablas temporales con las que llenar el disco.

Son ajustes que una sentencia SET de la sesión podría cambiar (son USERSET): por eso la barrera es que solo llega UNA
sentencia, un SELECT. Esto es la red por debajo.
"""

from django.conf import settings
from django.db import migrations

ROL = settings.ASISTENTE_SQL_USUARIO  # gastos_asistente_sql; en staging, otro (módulo 86)

ADELANTE = f"""
ALTER ROLE {ROL} SET default_transaction_read_only = on;
ALTER ROLE {ROL} SET statement_timeout = '10s';
ALTER ROLE {ROL} SET idle_in_transaction_session_timeout = '15s';
DO $$ BEGIN
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO %I', current_database(), current_user);  -- la app, sí
END $$;
"""

ATRAS = f"""
ALTER ROLE {ROL} RESET default_transaction_read_only;
ALTER ROLE {ROL} RESET statement_timeout;
ALTER ROLE {ROL} RESET idle_in_transaction_session_timeout;
DO $$ BEGIN
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("asistente", "0005_consultas_sql")]

    operations = [migrations.RunSQL(ADELANTE, ATRAS)]
