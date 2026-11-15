"""Aurora con IAM (módulo 86): cada conexión nueva lleva un token recién firmado, con y sin pool.

Contra el PostgreSQL de los tests, que sí tiene contraseña: el "token" que devuelve el doble es esa contraseña, así
que conectar funciona solo si el backend la pone en el sitio correcto y en cada conexión."""

from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from django.db import connection, connections

from core.infrastructure.database.aurora_iam import token as modulo_token
from core.infrastructure.database.aurora_iam.base import DatabaseWrapper
from core.infrastructure.database.aurora_iam.conexion_con_token_iam import ConexionConTokenIam


@pytest.fixture
def credenciales_falsas(monkeypatch):
    for nombre, valor in {
        "AWS_ACCESS_KEY_ID": "AKIATEST",
        "AWS_SECRET_ACCESS_KEY": "secreto",
        "AWS_SESSION_TOKEN": "",
    }.items():
        monkeypatch.setenv(nombre, valor) if valor else monkeypatch.delenv(nombre, raising=False)
    modulo_token._cliente_rds.cache_clear()
    yield
    modulo_token._cliente_rds.cache_clear()


@pytest.fixture
def tokens(mocker):
    """El doble del token: devuelve la contraseña real de los tests y cuenta cuántas veces se pidió."""
    pedidos = []

    def token(host, puerto, usuario):
        pedidos.append((host, int(puerto), usuario))
        return connection.settings_dict["PASSWORD"]

    for modulo in ("base", "conexion_con_token_iam"):
        mocker.patch(f"core.infrastructure.database.aurora_iam.{modulo}.token_de_iam", side_effect=token)
    return pedidos


@pytest.fixture
def wrapper():
    """Otra conexión a la base de datos de los tests, con el backend de Aurora. Registrada en `connections`: al
    conectar, django.contrib.postgres la busca ahí por su alias."""
    creadas = []

    def crear(alias, **opciones):
        datos = {**connection.settings_dict, "ENGINE": "core.infrastructure.database.aurora_iam", "OPTIONS": opciones}
        if opciones.get("pool"):
            datos["CONN_MAX_AGE"] = 0
        db = DatabaseWrapper(datos, alias=alias)
        connections[alias] = db
        creadas.append(db)
        return db

    yield crear
    for db in creadas:
        db.close_pool() if db.pool else db.close()
        del connections[db.alias]


def test_el_token_se_firma_en_local_para_ese_host_puerto_y_usuario(credenciales_falsas, settings):
    settings.AWS_REGION = "eu-west-1"
    url = modulo_token.token_de_iam("gastos.cluster-abc.eu-west-1.rds.amazonaws.com", 5432, "gastos")
    partes = urlsplit("https://" + url)
    parametros = parse_qs(partes.query)
    assert partes.hostname == "gastos.cluster-abc.eu-west-1.rds.amazonaws.com" and partes.port == 5432
    assert parametros["Action"] == ["connect"] and parametros["DBUser"] == ["gastos"]
    assert parametros["X-Amz-Expires"] == ["900"]  # 15 minutos
    assert "/eu-west-1/rds-db/" in parametros["X-Amz-Credential"][0]


def test_tls_verificado_contra_el_host():
    opciones = modulo_token.opciones_tls()
    assert opciones["sslmode"] == "verify-full"
    assert opciones["sslrootcert"].endswith("cacert.pem")


@pytest.mark.django_db(transaction=True)
def test_sin_pool_cada_conexion_pide_su_token(tokens, wrapper):
    db = wrapper("iam_sin_pool")
    for _ in range(2):
        db.ensure_connection()
        with db.cursor() as c:
            c.execute("SELECT 1")
        db.close()
    assert len(tokens) == 2
    assert tokens[0] == (db.settings_dict["HOST"], int(db.settings_dict["PORT"] or 5432), db.settings_dict["USER"])


@pytest.mark.django_db(transaction=True)
def test_con_pool_las_conexiones_nuevas_del_pool_tambien_piden_token(tokens, wrapper):
    db = wrapper("iam_con_pool", pool={"min_size": 0, "max_size": 2})
    assert db.pool.connection_class is ConexionConTokenIam
    pedidos_al_crear_el_pool = len(tokens)  # get_connection_params, al crear el pool: ese token no se usa más
    db.pool.open(wait=True)
    uno, dos = db.pool.getconn(), db.pool.getconn()  # dos conexiones a la vez: dos conexiones nuevas
    assert len(tokens) - pedidos_al_crear_el_pool == 2
    db.pool.putconn(uno)
    db.pool.putconn(dos)


@pytest.mark.django_db(transaction=True)
def test_sin_token_valido_no_entra(mocker, wrapper):
    mocker.patch("core.infrastructure.database.aurora_iam.base.token_de_iam", return_value="caducado")
    db = wrapper("iam_caducado")
    with pytest.raises(Exception) as error:
        db.ensure_connection()
    assert isinstance(error.value.__cause__ or error.value, psycopg.OperationalError)
