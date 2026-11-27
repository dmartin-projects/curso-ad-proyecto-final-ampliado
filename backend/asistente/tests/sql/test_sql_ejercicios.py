"""Ejercicios del módulo 101: un COMMIT colado contra los límites del rol, el coste estimado antes de ejecutar y la
auditoría."""

import logging
from datetime import date
from decimal import Decimal

import psycopg
import pytest

from asistente.domain.exceptions.consulta_sql_exception import ConsultaSQLException
from asistente.infrastructure.sql.consultas_sql_postgres import ConsultasSQLPostgres, _datos_de_conexion
from conftest import CategoriaFactory, CuentaFactory, HogarFactory, MovimientoFactory

METRICA = "gastos.asistente.consultas_sql"


# ── Ejercicio 1: un COMMIT colado, contra la red de debajo (los límites del rol, §3.1) ──
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("rol_sql")
def test_un_commit_colado_no_se_lleva_los_limites_del_rol():
    """Lo que haría una consulta con un COMMIT dentro si llegara por el protocolo SIMPLE (sin parámetros, varias
    sentencias): quitarse el solo lectura y el timeout de SU transacción y confirmarla. Lo que viene detrás vuelve a
    empezar con los ajustes del rol."""
    with psycopg.connect(**_datos_de_conexion()) as conexion, conexion.cursor() as c:
        c.execute(
            "SET TRANSACTION READ WRITE; SET LOCAL statement_timeout = 0; COMMIT; "
            "SELECT current_setting('transaction_read_only'), current_setting('statement_timeout')"
        )
        while c.nextset():  # varias sentencias, varios resultados: el que importa es el último
            pass
        assert c.fetchone() == ("on", "10s")  # la transacción siguiente, otra vez con la red
        conexion.rollback()
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            c.execute("SELECT 1; COMMIT; CREATE TABLE asistente_sql.robada AS SELECT 1")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("rol_sql")
def test_un_set_de_sesion_si_la_quita_por_eso_solo_llega_una_sentencia():
    """La red no es la barrera: son ajustes USERSET, y un SET de la sesión (no LOCAL) los cambia hasta que se cierra
    la conexión. Por eso lo que de verdad protege es que llegue UNA sentencia, un SELECT (el protocolo extendido)."""
    with psycopg.connect(**_datos_de_conexion(), autocommit=True) as conexion:
        conexion.execute("SET statement_timeout = 0")
        assert conexion.execute("SHOW statement_timeout").fetchone() == ("0",)


# ── Ejercicios 2 y 3, contra PostgreSQL ──
@pytest.fixture
def nuestro():
    hogar = HogarFactory(nombre="Nuestro")
    cuenta = CuentaFactory(hogar=hogar)
    for d in range(1, 4):
        MovimientoFactory(
            hogar=hogar, cuenta=cuenta, categoria=CategoriaFactory(hogar=hogar), importe=Decimal("-10"),
            fecha=date(2026, 10, d),
        )  # fmt: skip
    return hogar


def cuenta(telemetria, resultado):
    return telemetria.metrica(METRICA).get((("resultado", resultado),), 0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("rol_sql")
def test_una_consulta_demasiado_cara_ni_se_ejecuta(nuestro, settings, telemetria):
    """Un producto cartesiano de 1000 × 1000 × 1000 filas: el planificador lo calcula y se rechaza sin leer nada."""
    antes = cuenta(telemetria, "rechazada")
    sql = "select count(*) from generate_series(1, 1000) a, generate_series(1, 1000) b, generate_series(1, 1000) c"
    with pytest.raises(ConsultaSQLException, match="demasiado cara"):
        ConsultasSQLPostgres(arbol=False).ejecutar(nuestro.pk, sql)
    assert cuenta(telemetria, "rechazada") == antes + 1

    settings.ASISTENTE_SQL_COSTE_MAXIMO = 10**12  # con el límite muy alto, la misma la corta el statement_timeout
    with pytest.raises(ConsultaSQLException, match="tarda más"):
        ConsultasSQLPostgres(arbol=False).ejecutar(nuestro.pk, sql)
    assert cuenta(telemetria, "timeout") >= 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("rol_sql")
def test_cada_consulta_deja_una_linea_y_una_medida(nuestro, telemetria, caplog):
    antes = {r: cuenta(telemetria, r) for r in ("ok", "rechazada")}
    caplog.set_level(logging.INFO, logger="asistente.infrastructure.sql.consultas_sql_postgres")
    r = ConsultasSQLPostgres().ejecutar(nuestro.pk, "select count(*) from movimientos")
    assert r.filas == ((3,),)
    with pytest.raises(ConsultaSQLException):
        ConsultasSQLPostgres().ejecutar(nuestro.pk, "select pg_sleep(1)")

    # Solo las de las consultas: caplog recoge TODO el log (también, por ejemplo, avisos del estado del asistente)
    ok, rechazada = (rec.asistente_sql for rec in caplog.records if hasattr(rec, "asistente_sql"))
    assert ok["resultado"] == "ok" and ok["hogar_id"] == nuestro.pk and ok["filas"] == 1 and ok["coste"] > 0
    assert rechazada["resultado"] == "rechazada" and "pg_sleep" in rechazada["error"]
    assert "select" not in str(ok).lower()  # el SQL no va al log: su huella (puede llevar lo que el usuario escribió)
    assert len(ok["sql"]) == 12
    assert {r: cuenta(telemetria, r) - antes[r] for r in antes} == {"ok": 1, "rechazada": 1}
