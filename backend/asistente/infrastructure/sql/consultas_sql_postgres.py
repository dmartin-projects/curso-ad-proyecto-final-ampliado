# asistente/infrastructure/sql/consultas_sql_postgres.py — el SQL del modelo, con el rol del asistente (módulo 101)
"""Cinco barreras, de fuera adentro:

1. validar_sql (dominio): una sola consulta de lectura, sin comentarios (errores claros para el modelo);
1b. el árbol de sqlglot (validador_sqlglot): una lista BLANCA de vistas y funciones, leída sobre el SQL ya analizado;
2. la conexión es OTRA, la del rol `gastos_asistente_sql` (con psycopg, fuera del ORM: una conexión nueva por consulta
   y que ningún otro código de la app pueda usar por error): sin permisos de escritura y con SELECT solo en algunas
   columnas. Nunca un SET ROLE sobre la conexión de la app: `set_config('role', 'gastos', true)` en la consulta la
   devolvería a la app;
3. Row Level Security: el rol ve las filas del hogar escrito en `asistente_sql.contexto` para el pid de ESTA conexión,
   una tabla que el rol no puede ni leer ni escribir (la escribe aquí la conexión de la aplicación, antes, y la borra
   después);
4. la transacción: solo lectura, `statement_timeout` y un LIMIT por fuera (y nunca más filas de las que se leen).

Los ejercicios añaden: límites en el propio rol que un COMMIT no quita (ejercicio 1), el coste estimado con EXPLAIN
(ejercicio 2: lo absurdo ni se ejecuta) y una línea de log y una medida por consulta (ejercicio 3).
"""

import hashlib
import logging
import time

import psycopg
from django.conf import settings
from django.db import connections
from opentelemetry import metrics

from asistente.application.ports.i_consultas_sql import IConsultasSQL
from asistente.domain.exceptions.consulta_sql_exception import ConsultaSQLException
from asistente.domain.read_models.resultado_sql import ResultadoSQL
from asistente.infrastructure.sql.validador_sqlglot import validar_arbol
from core.infrastructure.database.aurora_iam.token import opciones_tls, token_de_iam

logger = logging.getLogger(__name__)
# Ejercicio 3: aquí y no en telemetria/instrumentos.py, porque las capas de infraestructura no se importan entre sí
# (import-linter). El nombre sigue nuestro prefijo; en Prometheus, gastos_asistente_consultas_sql_total{resultado}.
consultas_sql = metrics.get_meter("gastos.asistente").create_counter(
    "gastos.asistente.consultas_sql", unit="{consulta}", description="Consultas SQL del asistente, por resultado"
)


class ConsultasSQLPostgres(IConsultasSQL):
    def __init__(self, *, arbol: bool = True):
        self.arbol = arbol  # False solo en los tests de las barreras de PostgreSQL: para probarlas sin las de Python

    def disponible(self):
        # Con IAM (Aurora, módulo 86) no hay contraseña que mirar: el rol entra con un token, como la app
        return settings.DB_IAM or bool(settings.ASISTENTE_SQL_PASSWORD)

    def ejecutar(self, hogar_id, sql):
        limite = settings.ASISTENTE_SQL_FILAS
        inicio = time.perf_counter()
        # Ejercicio 3: lo que acaba en la línea de log (la huella del SQL, no el SQL)
        auditoria = {"hogar_id": hogar_id, "sql": hashlib.sha256(sql.encode()).hexdigest()[:12]}
        try:
            if self.arbol:
                validar_arbol(sql)  # el árbol, con una lista blanca de vistas y funciones
        except ConsultaSQLException as e:
            _auditar(auditoria, "rechazada", inicio, error=str(e))  # ejercicio 3
            raise
        try:
            with psycopg.connect(**_datos_de_conexion(), autocommit=False) as conexion, conexion.cursor() as c:
                c.execute("SET TRANSACTION READ ONLY")
                c.execute("SELECT set_config('statement_timeout', %s, true)", [f"{settings.ASISTENTE_SQL_SEGUNDOS}s"])
                c.execute("SELECT pg_backend_pid()")
                pid = c.fetchone()[0]
                _contexto(pid, hogar_id)
                try:
                    # Con un parámetro (el LIMIT), psycopg usa el protocolo extendido, que solo admite UNA sentencia:
                    # sin ninguno usaría el simple, que ejecuta "a; COMMIT; b" entero y el COMMIT quitaría el solo
                    # lectura y el statement_timeout. Por eso los "%" del SQL se duplican (si no, serían
                    # marcadores). Y la consulta va entre saltos de línea: un "--" al final no comentaría el LIMIT
                    envuelta = "SELECT * FROM (\n" + sql.replace("%", "%%") + "\n) AS consulta LIMIT %s"
                    parametros = [limite + 1]
                    auditoria["coste"] = _coste(c, envuelta, parametros)  # ejercicio 2: lo que PostgreSQL calcula
                    if auditoria["coste"] > settings.ASISTENTE_SQL_COSTE_MAXIMO:
                        raise ConsultaSQLException(
                            f"La consulta es demasiado cara (coste estimado {auditoria['coste']:.0f}): agrupa y filtra "
                            "antes, y evita productos cartesianos."
                        )
                    c.execute(envuelta, parametros)
                    columnas = tuple(d.name for d in c.description)
                    # El LIMIT de la consulta envuelta es lo que acota: con un cursor de cliente, psycopg ya tiene
                    # todo el resultado en memoria tras el execute, y fetchmany solo elige cuántas filas devolver.
                    # Ni el LIMIT ni work_mem acotan el TAMAÑO de una fila (repeat, string_agg): eso se recorta al
                    # convertirla (consultar_sql_tool._json); el statement_timeout limita el tiempo para construirla
                    filas = c.fetchmany(limite + 1)
                finally:
                    _contexto(pid, None)
                    conexion.rollback()  # solo leía: nada que confirmar
        except ConsultaSQLException as e:  # el coste (ejercicio 2)
            _auditar(auditoria, "rechazada", inicio, error=str(e))  # ejercicio 3
            raise
        except psycopg.Error as e:
            resultado = "timeout" if isinstance(e, psycopg.errors.QueryCanceled) else "error"
            _auditar(auditoria, resultado, inicio, error=type(e).__name__)  # ejercicio 3
            raise ConsultaSQLException(_explicar(e)) from e
        _auditar(auditoria, "ok", inicio, filas=min(len(filas), limite))  # ejercicio 3
        return ResultadoSQL(
            columnas, tuple(filas[:limite]), len(filas) > limite, int((time.perf_counter() - inicio) * 1000)
        )


def _coste(c, sql: str, parametros: list) -> float:
    """EXPLAIN sin ejecutar: el coste estimado por el planificador (unidades arbitrarias: ~1 por página leída). Para
    lo absurdo (un producto cartesiano de millones de filas) se rechaza ANTES; lo lento de otra forma (pg_sleep), lo
    corta el statement_timeout."""
    c.execute("EXPLAIN (FORMAT JSON) " + sql, parametros)
    return float(c.fetchone()[0][0]["Plan"]["Total Cost"])


def _auditar(datos: dict, resultado: str, inicio: float, **extra) -> None:
    """Ejercicio 3: una línea por consulta (sin el SQL, que puede llevar datos: su huella) y una métrica por resultado.
    Para ver, por ejemplo, un hogar que de pronto tiene diez consultas rechazadas: alguien está probando."""
    ms = int((time.perf_counter() - inicio) * 1000)
    logger.info(
        "Consulta SQL del asistente: %s",
        resultado,
        extra={"asistente_sql": {**datos, **extra, "ms": ms, "resultado": resultado}},
    )
    consultas_sql.add(1, {"resultado": resultado})


def _datos_de_conexion() -> dict:
    """La base de datos de la app (en los tests, la de pruebas: Django cambia el NAME), con el usuario del rol.
    En Aurora (módulo 86), con un token de IAM recién firmado y TLS verificado, como la conexión de la app."""
    d = connections["default"].settings_dict
    datos = {
        "host": d["HOST"],
        "port": d["PORT"] or 5432,
        "dbname": d["NAME"],
        "user": settings.ASISTENTE_SQL_USUARIO,
        "password": settings.ASISTENTE_SQL_PASSWORD,
        "connect_timeout": 5,
        "application_name": "gastos-asistente-sql",
    }
    if settings.DB_IAM:
        datos |= opciones_tls() | {"password": token_de_iam(datos["host"], datos["port"], datos["user"])}
    return datos


def _contexto(pid: int, hogar_id: int | None) -> None:
    """Con la conexión de la APLICACIÓN, en su propia transacción: tiene que estar confirmado para que la otra conexión
    lo vea. Dentro de un transaction.atomic() no lo estaría, y la consulta del modelo vería cero filas SIN ERROR (el
    modelo contestaría "no hay movimientos"): mejor un error nuestro, que se ve en el log.

    `desde`, para limpiar: si un proceso muere entre el INSERT y el finally (un SIGKILL, el time limit de Celery), su
    fila se queda. No expone nada (cada consulta hace su upsert antes de leer), pero la tabla crecería: cada INSERT se
    lleva de paso las de hace más de un minuto (con el ejercicio 1, el techo del propio rol es de 10 s)."""
    conexion = connections["default"]
    if conexion.in_atomic_block:
        raise RuntimeError("consultar_sql dentro de una transacción: el rol no vería el contexto (y daría cero filas)")
    with conexion.cursor() as c:
        if hogar_id is None:
            c.execute("DELETE FROM asistente_sql.contexto WHERE pid = %s", [pid])
        else:
            c.execute("DELETE FROM asistente_sql.contexto WHERE desde < now() - interval '1 minute'")
            c.execute(
                "INSERT INTO asistente_sql.contexto (pid, hogar_id) VALUES (%s, %s) "
                "ON CONFLICT (pid) DO UPDATE SET hogar_id = EXCLUDED.hogar_id, desde = now()",
                [pid, hogar_id],
            )


def _explicar(e: psycopg.Error) -> str:
    """El mensaje de PostgreSQL es lo que el modelo necesita para corregirse ("column «total» does not exist"), sin la
    consulta entera (ya la tiene) y recortado."""
    mensaje = ((e.diag.message_primary if e.diag else None) or str(e)).strip()
    if isinstance(e, psycopg.errors.DataError):
        # SQLSTATE clase 22: un VALOR de las filas no encaja, y PostgreSQL lo cita ("invalid input syntax for type
        # integer: «el concepto»"). El valor no viaja: puede ser texto de un extracto, y el modelo lo leería como un
        # mensaje nuestro. Basta la clase del error para corregir la consulta
        return f"Error de PostgreSQL: {mensaje.split(':', 1)[0]} (un valor de las filas no encaja: filtra o convierte)."
    if isinstance(e, psycopg.errors.QueryCanceled):
        return f"La consulta tarda más de {settings.ASISTENTE_SQL_SEGUNDOS} s: simplifícala (agrupa, filtra fechas)."
    if isinstance(e, psycopg.errors.InsufficientPrivilege):
        return f"Sin permiso: {mensaje}. Solo puedes leer las vistas movimientos, categorias, cuentas y presupuestos."
    return f"Error de PostgreSQL: {mensaje}"[:300]
