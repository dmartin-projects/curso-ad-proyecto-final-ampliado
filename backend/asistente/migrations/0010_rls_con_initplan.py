# Las políticas de RLS del rol del text-to-SQL, con el hogar en un sub-SELECT (revisión del módulo 101).
"""`USING (hogar_id = asistente_sql.hogar())` llama a la función UNA VEZ POR FILA en un recorrido secuencial: es
SECURITY DEFINER, y PostgreSQL no la inlinea. Cada llamada es otra consulta a asistente_sql.contexto. Con un índice
por hogar_id se evalúa una vez, pero el planificador no siempre lo elige (un agregado sobre casi toda la tabla).

`(SELECT asistente_sql.hogar())` es un InitPlan: se calcula una vez por consulta y el resto es comparar con un valor.
El patrón conocido para RLS con funciones; mismo resultado, mismas filas."""

from django.db import migrations

TABLAS = ["finanzas_movimiento", "finanzas_categoria", "finanzas_cuenta", "finanzas_presupuesto"]

ADELANTE = "".join(f"ALTER POLICY asistente_sql_hogar ON {t} USING (hogar_id = (SELECT asistente_sql.hogar()));\n" for t in TABLAS)
ATRAS = "".join(f"ALTER POLICY asistente_sql_hogar ON {t} USING (hogar_id = asistente_sql.hogar());\n" for t in TABLAS)


class Migration(migrations.Migration):
    dependencies = [("asistente", "0009_conectar_el_rol_sql")]

    operations = [migrations.RunSQL(ADELANTE, ATRAS)]
