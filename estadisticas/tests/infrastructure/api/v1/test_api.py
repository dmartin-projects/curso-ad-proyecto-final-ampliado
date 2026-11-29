"""La API de extremo a extremo: autenticación con el JWT de Django, permisos por hogar y los cálculos (módulos 85 y
89)."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from estadisticas.api import app
from estadisticas.infrastructure import container
from estadisticas.infrastructure.database.models.membresia_model import MembresiaModel
from estadisticas.infrastructure.database.models.movimiento_model import MovimientoModel
from estadisticas.infrastructure.database.models.sesion_cerrada_model import SesionCerradaModel
from estadisticas.infrastructure.database.sql.sqlalchemy_setup import sesion
from tests.fakes.reloj_fake import RelojFake

cliente = TestClient(app)
URL = "/estadisticas/v1/hogares/1"


@pytest.fixture(scope="module", autouse=True)
def _ciclo_de_vida():
    """`with cliente`: arranca el lifespan (el motor asíncrono) y usa UN event loop para todas las peticiones."""
    with cliente:
        yield


# Los datos, con la Session síncrona: la API y su motor asíncrono viven en el hilo del TestClient
def miembro(usuario_id=5, hogar_id=1):
    with sesion() as s, s.begin():
        s.add(MembresiaModel(hogar_id=hogar_id, usuario_id=usuario_id, rol="lector", version=1))


def movimiento(pk, fecha, importe, hogar_id=1, revisado=True):
    datos = {"categoria_id": None, "comercio_id": None, "origen": "manual", "revisado": revisado, "version": 1}
    with sesion() as s, s.begin():
        s.add(
            MovimientoModel(
                id=pk,
                hogar_id=hogar_id,
                cuenta_id=1,
                fecha=date.fromisoformat(fecha),
                importe=Decimal(importe),
                **datos,
            )
        )


def get(url, tk=None, **params):
    return cliente.get(url, params=params, headers={"Authorization": f"Bearer {tk}"} if tk else {})


# ── Autenticación y permisos ──
@pytest.mark.parametrize(
    "caso",
    ["sin_token", "firma_mala", "caducado", "refresh", "basura", "aud_ajena", "iss_ajeno"],
)
def test_401(token, caso):
    miembro()
    tk = {
        "sin_token": None,
        "firma_mala": token(5, firma_ajena=True),  # firmado con otra clave privada
        "caducado": token(5, caduca_en=-10),
        "refresh": token(5, tipo="refresh"),
        "basura": "esto.no.es-un-jwt",
        "aud_ajena": token(5, aud=["gastos-api"]),  # solo para la API de Django
        "iss_ajeno": token(5, iss="otro-emisor"),
    }[caso]
    assert get(f"{URL}/tendencia", tk).status_code == 401


def test_alg_none_rechazado(token):
    """El ataque clásico: un token sin firma que dice "alg": "none". algorithms=["RS256"] lo para."""
    import jwt

    miembro()
    falso = jwt.encode({"token_type": "access", "exp": 9999999999, "user_id": "5"}, None, algorithm="none")
    assert get(f"{URL}/tendencia", falso).status_code == 401


def test_hs256_con_la_clave_publica_rechazado(clave_publica):
    """La confusión de algoritmos: un token HS256 firmado con la clave PÚBLICA (la tiene cualquiera) como secreto.
    Un servicio que aceptara HS256 lo daría por bueno. algorithms=["RS256"] lo para."""
    import base64
    import hashlib
    import hmac
    import json

    miembro()

    def b64(datos: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(datos).encode()).rstrip(b"=").decode()

    datos = {"token_type": "access", "exp": 9999999999, "user_id": "5", "aud": "gastos-estadisticas", "iss": "gastos"}
    cuerpo = f"{b64({'alg': 'HS256', 'typ': 'JWT', 'kid': 'clave-1'})}.{b64(datos)}"
    firma = hmac.new(clave_publica.encode(), cuerpo.encode(), hashlib.sha256).digest()
    falso = f"{cuerpo}.{base64.urlsafe_b64encode(firma).rstrip(b'=').decode()}"
    assert get(f"{URL}/tendencia", falso).status_code == 401


def test_django_rota_la_clave_y_el_jwks_se_vuelve_a_pedir(token, jwks, par_de_claves):
    """Módulo 90: Django firma con una clave nueva (otro kid). El servicio no la conoce, vuelve a pedir el JWKS y
    acepta el token sin tocar su configuración. Un kid que tampoco está: 401, y sin otra petición a Django."""
    miembro()
    assert get(f"{URL}/tendencia", token(5)).status_code == 200
    pedidas = len(jwks.pedidas)
    privada, publica = par_de_claves()
    jwks.publicar(publica, "clave-2")  # Django ya firma con la nueva y la publica
    assert get(f"{URL}/tendencia", token(5, clave=privada, kid="clave-2")).status_code == 200
    assert len(jwks.pedidas) == pedidas + 1  # el kid desconocido: se vuelve a pedir, una vez
    assert get(f"{URL}/tendencia", token(5, clave=privada, kid="clave-3")).status_code == 401
    assert len(jwks.pedidas) == pedidas + 1  # se acaba de pedir: no se pregunta otra vez todavía


def test_con_django_caido_valen_las_ultimas_claves_conocidas(token, jwks):
    """Caducada la caché y sin respuesta de Django: un token válido sigue valiendo (stale-if-error), y no se le
    vuelve a preguntar en cada petición."""
    from estadisticas.infrastructure import container

    miembro()
    assert get(f"{URL}/tendencia", token(5)).status_code == 200
    container.claves_jwt().jwk_set_cache.jwk_set_with_timestamp.timestamp -= 301  # han pasado los 5 minutos
    jwks.caido = True
    pedidas = len(jwks.pedidas)
    assert get(f"{URL}/tendencia", token(5)).status_code == 200
    assert get(f"{URL}/tendencia", token(5)).status_code == 200
    assert len(jwks.pedidas) == pedidas + 1  # lo intentó una vez; la siguiente, de la caché


def test_sin_claves_conocidas_y_django_caido_es_un_503_no_un_401(token, jwks):
    """401 dice "el token no vale" (y la SPA cerraría la sesión); aquí lo que pasa es que no se puede comprobar."""
    miembro()
    jwks.caido = True
    r = get(f"{URL}/tendencia", token(5))
    assert r.status_code == 503 and "comprobar" in r.json()["detail"]


def test_el_access_de_una_sesion_cerrada_ya_no_vale(token):
    """Módulo 92: Django publica en gastos.sesiones las sesiones que se cierran; el token aún no ha caducado, pero
    su sesión ya no existe."""
    from datetime import UTC, datetime, timedelta

    miembro()
    assert get(f"{URL}/tendencia", token(5, sid="sesion-1")).status_code == 200
    with sesion() as s, s.begin():  # lo que guarda el consumidor al leer gastos.sesiones (con la Session síncrona)
        s.add(SesionCerradaModel(sid="sesion-1", hasta=datetime.now(UTC) + timedelta(minutes=10)))
    assert get(f"{URL}/tendencia", token(5, sid="sesion-1")).status_code == 401
    assert get(f"{URL}/tendencia", token(5, sid="sesion-2")).status_code == 200  # las demás sesiones, igual


def test_no_miembro_es_404(token):
    miembro(usuario_id=5)
    assert get(f"{URL}/tendencia", token(6)).status_code == 404  # 404: ni siquiera se sabe si el hogar existe
    assert get(f"{URL}/tendencia", token(5)).status_code == 200


# ── Cálculos ──
def test_tendencia_con_meses_vacios(token):
    miembro()
    movimiento(1, "2026-08-03", "-30.00")
    movimiento(2, "2026-08-20", "-20.50")
    movimiento(3, "2026-10-01", "2000.00")
    movimiento(4, "2026-10-02", "-100.00")
    movimiento(5, "2026-10-02", "-999.00", hogar_id=2)  # de otro hogar: no cuenta
    r = get(f"{URL}/tendencia", token(5), meses=3, hasta="2026-10")
    assert r.status_code == 200
    assert r.json()["meses"] == [
        {"mes": "2026-08", "gastos": "50.50", "ingresos": "0", "ahorro": "-50.50"},
        {"mes": "2026-09", "gastos": "0", "ingresos": "0", "ahorro": "0"},  # sin movimientos, pero está
        {"mes": "2026-10", "gastos": "100.00", "ingresos": "2000.00", "ahorro": "1900.00"},
    ]


def test_dias_semana(token):
    miembro()
    # Septiembre de 2026: empieza en martes y tiene 30 días → 5 martes y 5 miércoles, 4 de los demás
    assert date(2026, 9, 1).isoweekday() == 2
    movimiento(1, "2026-09-01", "-50.00")  # martes
    movimiento(2, "2026-09-08", "-50.00")  # martes
    movimiento(3, "2026-09-07", "-40.00")  # lunes
    movimiento(4, "2026-09-09", "100.00")  # miércoles, ingreso: no es gasto
    movimiento(5, "2026-08-31", "-999.00")  # agosto: fuera del periodo
    r = get(f"{URL}/dias-semana", token(5), meses=1, hasta="2026-09").json()
    assert (r["desde"], r["hasta"]) == ("2026-09-01", "2026-09-30")
    medias = {d["nombre"]: d["gasto_medio"] for d in r["dias"]}
    assert medias["martes"] == "20.00"  # 100 € entre 5 martes
    assert medias["lunes"] == "10.00"  # 40 € entre 4 lunes
    assert medias["miércoles"] == "0.00"


def test_el_mes_en_curso_solo_cuenta_hasta_hoy(token):
    miembro()
    hoy = container.reloj().hoy()  # el mismo "hoy" que la API: el reloj del composition root
    r = get(f"{URL}/dias-semana", token(5), meses=1).json()
    assert r["desde"] == f"{hoy:%Y-%m}-01" and r["hasta"] == hoy.isoformat()


def test_un_mes_futuro_cuenta_como_el_actual(token):
    miembro()
    hoy = container.reloj().hoy()  # el mismo "hoy" que la API: el reloj del composition root
    r = get(f"{URL}/dias-semana", token(5), meses=1, hasta=f"{hoy.year + 1}-{hoy.month:02d}")
    assert r.status_code == 200
    assert (r.json()["desde"], r.json()["hasta"]) == (f"{hoy:%Y-%m}-01", hoy.isoformat())
    assert all(d["gasto_medio"] == "0.00" for d in r.json()["dias"])  # sin gastos: 0, nunca "-0.00"


@pytest.fixture
def el_15_de_octubre():
    """El reloj sale del composition root: en un test se cambia sin tocar el código (módulo 89)."""
    app.dependency_overrides[container.reloj] = lambda: RelojFake(date(2026, 10, 15))
    yield
    app.dependency_overrides.clear()


def test_hoy_es_una_dependencia(token, el_15_de_octubre):
    miembro()
    movimiento(1, "2026-10-14", "-30.00")  # miércoles
    movimiento(2, "2026-10-16", "-99.00")  # "mañana": no puede existir aún, pero si existiera no contaría
    r = get(f"{URL}/dias-semana", token(5), meses=1).json()
    assert (r["desde"], r["hasta"]) == ("2026-10-01", "2026-10-15")
    assert r["dias"][2] == {"dia": 3, "nombre": "miércoles", "gasto_medio": "15.00"}  # 30 € ÷ 2 miércoles
    assert get(f"{URL}/tendencia", token(5), meses=1).json()["meses"][0]["mes"] == "2026-10"


@pytest.mark.parametrize(
    "ruta, params",
    [
        ("tendencia", {"hasta": "octubre"}),
        ("tendencia", {"hasta": "2026-1"}),  # el mes, con dos dígitos
        ("tendencia", {"hasta": "9999-12"}),  # el mes siguiente ya no cabe en date: sin validarlo, un 500
        ("dias-semana", {"hasta": "0001-01", "meses": 12}),  # el primero del periodo, tampoco
    ],
)
def test_hasta_mal_formado(token, ruta, params):
    miembro()
    assert get(f"{URL}/{ruta}", token(5), **params).status_code == 422


def test_salud():
    assert get("/estadisticas/v1/salud").json() == {"bd": "ok", "ultimo_evento": None}


# ── Módulo 85, ejercicio 4 ──
def test_sin_revisar(token):
    miembro()
    movimiento(1, "2026-09-03", "-30.00", revisado=False)
    movimiento(2, "2026-09-04", "-20.00", revisado=False)
    movimiento(3, "2026-09-05", "-99.00")  # revisado: no cuenta
    movimiento(4, "2026-10-01", "1500.00", revisado=False)  # ingreso sin revisar: cuenta, pero no suma gasto
    r = get(f"{URL}/sin-revisar", token(5), meses=2, hasta="2026-10").json()
    assert r["meses"] == [
        {"mes": "2026-09", "movimientos": 2, "gastos": "50.00"},
        {"mes": "2026-10", "movimientos": 1, "gastos": "0"},
    ]


# ── Ejercicio 2: una v2 que convive con la v1 ──
def test_v2_tendencia_con_tasa_de_ahorro(token):
    miembro()
    movimiento(1, "2026-09-03", "-30.00")
    movimiento(2, "2026-10-01", "2000.00")
    movimiento(3, "2026-10-02", "-500.00")
    params = {"meses": 2, "hasta": "2026-10"}
    v2 = get("/estadisticas/v2/hogares/1/tendencia", token(5), **params).json()
    assert [(m["mes"], m["tasa_ahorro"]) for m in v2["meses"]] == [("2026-09", None), ("2026-10", "75.0")]
    v1 = get(f"{URL}/tendencia", token(5), **params).json()  # la v1, igual que siempre
    assert v1["meses"][1] == {"mes": "2026-10", "gastos": "500.00", "ingresos": "2000.00", "ahorro": "1500.00"}
    assert get("/estadisticas/v2/hogares/1/tendencia", token(6)).status_code == 404  # mismas dependencias
