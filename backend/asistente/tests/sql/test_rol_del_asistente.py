"""Módulo 101: lo que puede y lo que no puede hacer el SQL del modelo. Cada test es un ataque o un error que pasa de
verdad (y la barrera que lo para), contra PostgreSQL: lo que importa aquí no se puede probar con fakes.

Con el árbol (sqlglot) apagado: casi todos estos ataques ya los pararía él, y aquí se prueba que, si se le
escapara alguno, PostgreSQL lo para igual.

Con transaction=True: la consulta va por OTRA conexión (la del rol), que no vería nada de lo que el test escribiera
dentro de su transacción."""

from datetime import date
from decimal import Decimal

import psycopg
import pytest

from asistente.domain.exceptions.consulta_sql_exception import ConsultaSQLException
from asistente.infrastructure.sql.consultas_sql_postgres import ConsultasSQLPostgres, _datos_de_conexion
from conftest import CategoriaFactory, CuentaFactory, HogarFactory, MovimientoFactory

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.usefixtures("rol_sql"),
]


@pytest.fixture
def dos_hogares():
    nuestro, otro = HogarFactory(nombre="Nuestro"), HogarFactory(nombre="Otro")
    cuentas = {h: CuentaFactory(hogar=h, nombre="Común") for h in (nuestro, otro)}
    for hogar, importe in ((nuestro, "-12.50"), (nuestro, "-30.00"), (otro, "-999.00")):
        cuenta = cuentas[hogar]
        MovimientoFactory(
            hogar=hogar, cuenta=cuenta, categoria=CategoriaFactory(hogar=hogar), importe=Decimal(importe),
            fecha=date(2026, 10, 1), notas="nota privada",
        )  # fmt: skip
    return nuestro, otro


def consultar(hogar, sql):
    return ConsultasSQLPostgres(arbol=False).ejecutar(hogar.pk, sql)


def test_solo_ve_su_hogar(dos_hogares):
    nuestro, _ = dos_hogares
    r = consultar(nuestro, "select count(*) as n, sum(importe) as total from movimientos")
    assert (r.columnas, r.filas) == (("n", "total"), ((2, Decimal("-42.50")),))


def test_ni_preguntando_por_otro_hogar_a_la_tabla_de_verdad(dos_hogares):
    nuestro, otro = dos_hogares
    r = consultar(nuestro, f"select count(*) from public.finanzas_movimiento where hogar_id = {otro.pk}")
    assert r.filas == ((0,),)  # la RLS filtra también la tabla, no solo la vista


def test_los_comercios_tambien_son_de_su_hogar(dos_hogares):
    """Migración 0005: la misma política que el resto (el comercio dice de qué hogar es). Ve los suyos, aunque ningún
    movimiento los use todavía, y ninguno de otro hogar."""
    from finanzas.models import Comercio

    nuestro, otro = dos_hogares
    Comercio.objects.create(hogar=nuestro, nombre="Frutería de Ana")
    Comercio.objects.create(hogar=otro, nombre="Bar Manolo")
    r = consultar(nuestro, "select nombre from public.finanzas_comercio")
    assert r.filas == (("Frutería de Ana",),)


def test_no_puede_cambiarse_de_hogar(dos_hogares):
    """El hogar no está en una variable que la consulta pueda cambiar: está en una tabla que el rol no puede escribir."""
    nuestro, otro = dos_hogares
    r = consultar(nuestro, f"select set_config('gastos.hogar_id', '{otro.pk}', true), count(*) from movimientos")
    assert r.filas[0][1] == 2
    with pytest.raises(ConsultaSQLException, match="Sin permiso"):
        consultar(nuestro, "select * from asistente_sql.contexto")  # ni siquiera puede leerla


def test_no_puede_volver_a_ser_la_aplicacion(dos_hogares):
    nuestro, _ = dos_hogares
    with pytest.raises(ConsultaSQLException, match="(?i)permission|permiso"):
        consultar(nuestro, "select set_config('role', 'gastos', true)")


def test_ni_columnas_privadas_ni_escribir(dos_hogares):
    nuestro, _ = dos_hogares
    with pytest.raises(ConsultaSQLException, match="Sin permiso"):
        consultar(nuestro, "select notas from public.finanzas_movimiento")
    with pytest.raises(ConsultaSQLException):
        consultar(nuestro, "with x as (delete from public.finanzas_movimiento returning 1) select * from x")


def test_lenta_se_corta(dos_hogares):
    nuestro, _ = dos_hogares
    with pytest.raises(ConsultaSQLException, match="tarda más de 2 s"):
        consultar(nuestro, "select pg_sleep(3)")


def test_las_filas_tienen_tope(dos_hogares, settings):
    nuestro, _ = dos_hogares
    settings.ASISTENTE_SQL_FILAS = 5
    r = consultar(nuestro, "select generate_series(1, 100) as n")
    assert (len(r.filas), r.recortado) == (5, True)


def test_sin_contexto_no_ve_nada(dos_hogares):
    """Si el contexto no se escribiera (un fallo nuestro), el rol no vería nada: falla cerrado."""
    import psycopg

    from asistente.infrastructure.sql.consultas_sql_postgres import _datos_de_conexion

    with psycopg.connect(**_datos_de_conexion()) as conexion:
        assert conexion.execute("select count(*) from movimientos").fetchone() == (0,)


def test_el_hogar_se_calcula_una_vez_por_consulta_y_no_una_por_fila():
    """La política con un sub-SELECT (migración 0005): un InitPlan. Con la función a secas, en un Seq Scan, PostgreSQL
    la llamaría una vez por fila (es SECURITY DEFINER: no la inlinea)."""
    import psycopg

    from asistente.infrastructure.sql.consultas_sql_postgres import _datos_de_conexion

    with psycopg.connect(**_datos_de_conexion()) as conexion:
        conexion.execute("set enable_indexscan = off; set enable_bitmapscan = off")  # el caso malo: un Seq Scan
        plan = "\n".join(
            f[0] for f in conexion.execute("explain (costs off) select importe from public.finanzas_movimiento")
        )
    assert "Seq Scan" in plan and "InitPlan" in plan, plan


def test_las_vistas_solo_usan_columnas_que_el_rol_puede_leer():
    """security_invoker: la vista se lee con los permisos del rol. Una columna nueva en una vista que no esté en su GRANT
    sería un "permission denied" en la primera pregunta. Y la lista dice qué columnas de finanzas atan las vistas."""
    from django.conf import settings
    from django.db import connection

    with connection.cursor() as c:
        c.execute(
            "select table_name, column_name from information_schema.view_column_usage where view_schema = 'asistente_sql'"
        )
        usadas = set(c.fetchall())
        c.execute(
            "select table_name, column_name from information_schema.column_privileges "
            "where grantee = %s and privilege_type = 'SELECT'",
            [settings.ASISTENTE_SQL_USUARIO],
        )
        concedidas = set(c.fetchall())
    assert usadas and usadas <= concedidas, usadas - concedidas


def test_una_sola_sentencia_aunque_el_validador_fallara(dos_hogares):
    """Sin el validador (arbol=False), un ";" con un COMMIT en medio quitaría el solo lectura y el timeout si se
    enviara por el protocolo simple. Con un parámetro (el LIMIT), psycopg usa el extendido: PostgreSQL no acepta
    más de una sentencia y no ejecuta ninguna."""
    nuestro, _ = dos_hogares
    with pytest.raises(ConsultaSQLException):
        consultar(nuestro, "select 1 as a) as x; commit; select (1")


def test_los_porcentajes_del_sql_no_son_marcadores(dos_hogares):
    nuestro, _ = dos_hogares
    r = consultar(nuestro, "select count(*) from movimientos where concepto like '%'")
    assert r.filas == ((2,),)


def test_dentro_de_una_transaccion_es_un_error_y_no_cero_filas(dos_hogares):
    """El contexto, sin confirmar, no lo vería la conexión del rol: la consulta daría cero filas sin error."""
    from django.db import transaction

    nuestro, _ = dos_hogares
    with pytest.raises(RuntimeError, match="dentro de una transacción"), transaction.atomic():
        consultar(nuestro, "select count(*) from movimientos")


def test_las_filas_de_un_proceso_que_murio_se_limpian_solas(dos_hogares):
    from django.db import connection

    nuestro, _ = dos_hogares
    with connection.cursor() as c:  # lo que deja un SIGKILL entre el INSERT y el finally
        c.execute(
            "insert into asistente_sql.contexto (pid, hogar_id, desde) values (999999, 1, now() - interval '1 hour')"
        )
    consultar(nuestro, "select count(*) from movimientos")
    with connection.cursor() as c:
        c.execute("select count(*) from asistente_sql.contexto")
        assert c.fetchone() == (0,)


def test_con_iam_la_tool_esta_disponible_sin_contrasena(settings):
    """Módulo 86: con Aurora no hay ASISTENTE_SQL_PASSWORD que mirar; el rol entra con un token, como la app."""
    settings.ASISTENTE_SQL_PASSWORD = ""
    settings.DB_IAM = False
    assert not ConsultasSQLPostgres().disponible()
    settings.DB_IAM = True
    assert ConsultasSQLPostgres().disponible()


def test_el_rol_lleva_sus_limites_y_no_crea_tablas_temporales():
    with psycopg.connect(**_datos_de_conexion(), autocommit=True) as conexion:
        ajustes = dict(conexion.execute(
            "select name, setting from pg_settings where name in "
            "('default_transaction_read_only', 'statement_timeout', 'idle_in_transaction_session_timeout')"
        ).fetchall())  # fmt: skip
        assert ajustes == {
            "default_transaction_read_only": "on",
            "statement_timeout": "10000",  # milisegundos: el techo, aunque la consulta se salga de su transacción
            "idle_in_transaction_session_timeout": "15000",
        }
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):  # de entrada, solo lectura
            conexion.execute("create temp table relleno as select generate_series(1, 10)")
        # Y aunque una consulta colara un BEGIN READ WRITE (un SET lo puede todo): sin TEMPORARY, ni así
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conexion.transaction():
            conexion.execute("set transaction read write")
            conexion.execute("create temp table relleno as select generate_series(1, 10)")
