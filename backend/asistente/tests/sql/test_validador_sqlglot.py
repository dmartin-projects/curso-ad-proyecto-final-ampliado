"""Módulo 101: el SQL del modelo, leído como un árbol (sqlglot). Sin PostgreSQL: es la barrera de Python que da al
modelo errores claros; lo que no se puede saltar lo prueba test_rol_del_asistente.py, con el árbol apagado."""

import pytest

from asistente.domain.exceptions.consulta_sql_exception import ConsultaSQLException
from asistente.infrastructure.sql.validador_sqlglot import validar_arbol


@pytest.mark.parametrize(
    "sql, error",
    [
        ("select * from public.finanzas_movimiento", "Solo las vistas"),
        ("select * from movimientos m join usuarios_usuario u on true", "usuarios_usuario"),
        ("select * from asistente_sql.contexto", "contexto"),
        ("select pg_sleep(3)", "pg_sleep"),
        ("select set_config('role', 'gastos', true)", "set_config"),
        ("select pg_read_file('/etc/passwd')", "pg_read_file"),
        ("select * from dblink('host=otra', 'select 1') as t(x int)", "(?i)dblink"),
        ("with b as (delete from movimientos returning *) select * from b", "DELETE"),
        ("select * into copia from movimientos", "INTO"),
        # Lo que cualquier rol de PostgreSQL puede leer o hacer, y la RLS no cubre (revisión del 101, §7)
        ("select table_name, column_name from information_schema.columns", "Solo las vistas"),
        ("select relname from pg_catalog.pg_class", "Solo las vistas"),
        ("select query from pg_stat_activity", "Solo las vistas"),
        ("select pg_terminate_backend(pid) from movimientos", "pg_terminate_backend"),
        ("select pg_advisory_lock(1)", "pg_advisory_lock"),
        ("select pg_notify('canal', 'x')", "pg_notify"),
        ("select current_setting('statement_timeout')", "current_setting"),
        ("select 1; select 2", "Una sola"),
        ("selec concepto from movimientos", "No se entiende|Solo consultas"),
    ],
)
def test_lo_que_el_arbol_no_deja(sql, error):
    with pytest.raises(ConsultaSQLException, match=error):
        validar_arbol(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "select c.nombre, sum(m.importe) as total from movimientos m join categorias c on c.nombre = m.categoria "
        "group by 1 order by 2",
        "with mes as (select date_trunc('month', fecha) as mes, sum(importe) as t from movimientos group by 1) "
        "select to_char(mes, 'YYYY-MM'), t from mes",
        "select extract(year from fecha), count(*), coalesce(sum(importe), 0) from asistente_sql.movimientos group by 1",
        "select nombre from cuentas union all select nombre from categorias",
    ],
)
def test_lo_que_el_arbol_deja(sql):
    validar_arbol(sql)  # sin excepción
