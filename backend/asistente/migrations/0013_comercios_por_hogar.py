# La política de RLS de los comercios, ahora que cada comercio es de un hogar (finanzas 0003-0005, módulo 70).
"""Con el catálogo global, el rol del text-to-SQL veía los comercios que aparecen en los movimientos de su hogar (un
EXISTS sobre finanzas_movimiento, que a su vez filtra la RLS). Ahora la fila dice de qué hogar es: la misma política
que las otras cuatro tablas, con el hogar en un sub-SELECT (0010). Ve también los comercios de su hogar que aún no
tiene ningún movimiento; ninguno de otro hogar, igual que antes."""

from django.conf import settings
from django.db import migrations

ROL = settings.ASISTENTE_SQL_USUARIO  # gastos_asistente_sql; en staging, otro (módulo 86)

ADELANTE = f"""
GRANT SELECT (hogar_id) ON finanzas_comercio TO {ROL};
ALTER POLICY asistente_sql_hogar ON finanzas_comercio USING (hogar_id = (SELECT asistente_sql.hogar()));
"""
ATRAS = f"""
ALTER POLICY asistente_sql_hogar ON finanzas_comercio
    USING (EXISTS (SELECT 1 FROM finanzas_movimiento m WHERE m.comercio_id = finanzas_comercio.id));
REVOKE SELECT (hogar_id) ON finanzas_comercio FROM {ROL};
"""


class Migration(migrations.Migration):
    dependencies = [("asistente", "0012_conversacion_antigua"), ("finanzas", "0005_comercio_unico_por_hogar")]

    operations = [migrations.RunSQL(ADELANTE, ATRAS)]
