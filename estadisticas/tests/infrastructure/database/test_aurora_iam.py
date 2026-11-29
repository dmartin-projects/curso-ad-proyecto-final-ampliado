"""Aurora con IAM (módulo 86): cada conexión nueva del pool de SQLAlchemy lleva un token recién firmado.

Contra el PostgreSQL de los tests: el "token" del doble es su contraseña, así que conectar solo funciona si el
motor la pone en cada conexión."""

from unittest.mock import Mock

from sqlalchemy import text
from sqlalchemy.engine import make_url

from estadisticas.ajustes import Ajustes
from estadisticas.infrastructure.database.sql import sqlalchemy_setup


def _sin_contrasena(url: str) -> tuple[str, str]:
    u = make_url(url)
    return u.set(password=None).render_as_string(hide_password=False), u.password


def test_cada_conexion_nueva_pide_su_token(monkeypatch):
    url, contrasena = _sin_contrasena(Ajustes().database_url)
    monkeypatch.setattr(sqlalchemy_setup, "_opciones_tls", dict)  # el PostgreSQL de los tests no tiene TLS
    cliente = Mock()
    cliente.generate_db_auth_token.return_value = contrasena
    monkeypatch.setattr(sqlalchemy_setup, "_cliente_rds", lambda region: cliente)

    motor = sqlalchemy_setup.crear_motor(Ajustes(database_url=url, db_iam=True))
    with motor.connect() as uno, motor.connect() as dos:  # a la vez: dos conexiones nuevas
        assert uno.execute(text("select 1")).scalar() == dos.execute(text("select 1")).scalar() == 1
    motor.dispose()

    assert cliente.generate_db_auth_token.call_count == 2
    datos = cliente.generate_db_auth_token.call_args.kwargs
    u = make_url(url)
    assert (datos["DBHostname"], datos["Port"], datos["DBUsername"]) == (u.host, u.port or 5432, u.username)


def test_tls_verificado_solo_con_iam(monkeypatch):
    crear = Mock()
    monkeypatch.setattr(sqlalchemy_setup, "create_engine", crear)
    monkeypatch.setattr(sqlalchemy_setup.event, "listens_for", lambda *a: lambda f: f)
    sqlalchemy_setup.crear_motor(Ajustes(database_url="postgresql+psycopg://e@aurora.example/x", db_iam=True))
    sqlalchemy_setup.crear_motor(Ajustes(database_url="postgresql+psycopg://e:clave@localhost/x"))
    con_iam, sin_iam = (llamada.kwargs["connect_args"] for llamada in crear.call_args_list)
    assert con_iam["sslmode"] == "verify-full" and con_iam["sslrootcert"].endswith("cacert.pem")
    assert sin_iam == {}
