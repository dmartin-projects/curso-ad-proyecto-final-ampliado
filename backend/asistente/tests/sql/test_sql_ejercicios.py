"""Ejercicios del módulo 101: los límites del rol, el coste estimado antes de ejecutar y la auditoría."""

import logging
from datetime import date
from decimal import Decimal

import psycopg
import pytest

from asistente.domain.exceptions.consulta_sql_exception import ConsultaSQLException
from asistente.infrastructure.sql.consultas_sql_postgres import ConsultasSQLPostgres, _datos_de_conexion
from conftest import CategoriaFactory, CuentaFactory, HogarFactory, MovimientoFactory

METRICA = "gastos.asistente.consultas_sql"


# ── Ejercicio 1: límites en el rol, que un COMMIT no quita ──
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("rol_sql")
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
