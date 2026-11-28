"""La topología y los permisos como código (módulo 122), sin broker: infra/rabbitmq/definitions.json y el script que le
pone las contraseñas."""

import base64
import hashlib
import json
import re
import stat

from eventos.tests.infrastructure.rabbitmq.broker import rmq

d = rmq.definiciones
DEFS = d.topologia()
PERMISOS = {(p["user"], p["vhost"]): p for p in DEFS["permissions"]}


def test_cada_cola_de_trabajo_tiene_su_dlq_y_su_limite_de_entregas():
    politicas = {p["pattern"]: p["definition"] for p in DEFS["policies"]}
    for cola in ("maquetador.encargos", "gastos.informes.respuestas"):
        definicion = politicas[f"^{re.escape(cola)}$"]
        assert definicion["dead-letter-exchange"] == f"{cola}.dlx" and definicion["delivery-limit"] == 5


def test_sin_guest_y_un_usuario_por_proceso():
    assert {u["name"] for u in DEFS["users"]} == {
        "gastos-celery", "gastos-comandos", "gastos-respuestas", "maquetador", "monitor"
    }  # fmt: skip
    assert all(u["password_hash"] == "" for u in DEFS["users"])  # en el repositorio, ni hashes


def test_ningun_servicio_configura_y_cada_uno_solo_lo_suyo():
    def puede(usuario, permiso, nombre, vhost="/servicios"):
        p = PERMISOS.get((usuario, vhost))
        return p is not None and re.search(p[permiso], nombre) is not None

    for usuario in ("gastos-comandos", "gastos-respuestas", "maquetador"):
        assert PERMISOS[(usuario, "/servicios")]["configure"] == "^$"
        assert (usuario, "/") not in PERMISOS  # el vhost de Celery, no
    assert puede("gastos-comandos", "write", "maquetador.encargos")
    assert not puede("gastos-comandos", "read", "maquetador.encargos")
    assert puede("maquetador", "read", "maquetador.encargos") and not puede(
        "maquetador", "write", "maquetador.encargos"
    )
    assert puede("maquetador", "write", "gastos.informes.respuestas")
    assert not puede("maquetador", "write", "amq.default")  # con el exchange por defecto llegaría a cualquier cola
    assert puede("gastos-respuestas", "read", "gastos.informes.respuestas")
    assert not puede("gastos-respuestas", "write", "maquetador.encargos")
    assert ("gastos-celery", "/servicios") not in PERMISOS
    assert puede("gastos-celery", "write", "amq.default", "/") and puede("gastos-celery", "read", "default", "/")
    assert not puede("gastos-celery", "read", "maquetador.encargos", "/")
    assert all(PERMISOS[("monitor", v)] == {**PERMISOS[("monitor", v)], "configure": "^$", "write": "^$", "read": "^$"}
               for v in ("/", "/servicios"))  # fmt: skip


def test_el_hash_es_el_de_rabbitmq():
    h = base64.b64decode(d.hash_de("secreto", sal=b"\x01\x02\x03\x04"))
    assert h[:4] == b"\x01\x02\x03\x04" and h[4:] == hashlib.sha256(b"\x01\x02\x03\x04secreto").digest()
    assert d.hash_de("secreto") != d.hash_de("secreto")  # otra sal cada vez


def test_generar_solo_crea_los_usuarios_con_contrasena(tmp_path):
    salida = tmp_path / "rabbitmq" / "definitions.json"
    presentes = d.generar(salida, {d.variable("maquetador"): "m", d.variable("gastos-celery"): "c"})
    resultado = json.loads(salida.read_text())
    assert presentes == ["gastos-celery", "maquetador"]
    assert {p["user"] for p in resultado["permissions"]} == {"gastos-celery", "maquetador"}
    assert '"m"' not in salida.read_text() and all(u["password_hash"] for u in resultado["users"])
    assert stat.S_IMODE(salida.stat().st_mode) == 0o644  # lo lee el broker (otro uid), dentro de un directorio 0700


def test_las_de_desarrollo_no_cambian_ni_se_ven(tmp_path):
    primeras = d.desarrollo(tmp_path)
    assert d.desarrollo(tmp_path) == primeras and set(primeras) == {u["name"] for u in DEFS["users"]}
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700
    assert stat.S_IMODE((tmp_path / "relay.env").stat().st_mode) == 0o600
    assert (tmp_path / "relay.env").read_text().startswith("RABBITMQ_COMANDOS_USUARIO=gastos-comandos\n")
    assert all(c not in (tmp_path / "definitions.json").read_text() for c in primeras.values())


def test_si_docker_dejo_una_carpeta_vacia_en_su_sitio_la_quita(tmp_path):
    """Con el broker arrancado antes (el bind mount de un archivo que no existe), Docker crea definitions.json como
    carpeta vacía: no hay nada que perder, y sin esto os.replace fallaría con IsADirectoryError."""
    (tmp_path / "definitions.json").mkdir()
    d.desarrollo(tmp_path)
    assert json.loads((tmp_path / "definitions.json").read_text())["users"]


def test_con_vhost_copia_la_topologia_y_los_permisos():
    copia = d.con_vhost(DEFS, "/otro")
    assert {q["vhost"] for q in copia["queues"]} == {"/otro"} and len(copia["queues"]) == 7
    assert {p["user"] for p in copia["permissions"]} == {
        "gastos-comandos",
        "gastos-respuestas",
        "maquetador",
        "monitor",
    }
    assert "users" not in copia
