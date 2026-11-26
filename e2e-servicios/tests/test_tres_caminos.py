"""El E2E entre servicios (módulo 124): cada camino de punta a punta, con la seguridad de producción, y su traza entera.

Contra servicios que ya están en marcha (procesos.py, o los mismos como contenedores): lo que necesita, en el JSON de
E2E_CONTEXTO. Habla con Django como la SPA (login con contraseña, el JWT en Authorization) y lee las trazas del archivo
del collector del E2E (infra/observabilidad/otelcol.test.yaml). Cada petición a Django devuelve su trace_id en la
cabecera `traceresponse` (módulo 84): así se encuentra la traza de cada camino.

  1. Kafka: un movimiento nuevo llega a la proyección de estadísticas (relay → Kafka → consumidor).
  2. gRPC + REST OBO: la vista previa del informe, con la sección de estadísticas pedida en nombre de la persona.
  3. REST M2M + RabbitMQ: el informe pedido, con la sección pedida en nombre de gastos-backend y el PDF por la cola.
  4. Un token de otra audiencia contra el endpoint interno de estadísticas: 401.
"""

import io
import json
import os
import ssl
import time
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import httpx
import pypdfium2
import pytest

CONTEXTO = json.loads(Path(os.environ["E2E_CONTEXTO"]).read_text())
MES = f"{date.today().replace(day=1) - timedelta(days=1):%Y-%m}"  # el mes pasado: el del informe del día 1
CON_ESTADISTICAS = "El día de la semana con más gasto"
SIN_ESTADISTICAS = "Las estadísticas no estaban disponibles"


# ── Las trazas del collector ──
def spans_de(traza: str) -> list[dict]:
    """Los spans de una traza, del archivo del collector: [{servicio, nombre, id, padre, kind, atributos}]."""
    encontrados = []
    contenido = Path(CONTEXTO["trazas"]).read_text()
    lineas = contenido.splitlines()
    if lineas and not contenido.endswith("\n"):
        lineas.pop()  # la última, sin su salto de línea: el collector aún la está escribiendo
    for linea in lineas:
        for rs in json.loads(linea).get("resourceSpans", []):
            recurso = {a["key"]: _valor(a["value"]) for a in rs["resource"].get("attributes", [])}
            for ss in rs.get("scopeSpans", []):
                for s in ss.get("spans", []):
                    if s["traceId"] == traza:
                        encontrados.append({
                            "servicio": recurso.get("service.name"), "nombre": s["name"], "id": s["spanId"],
                            "padre": s.get("parentSpanId", ""), "kind": s.get("kind"),
                            "atributos": {a["key"]: _valor(a["value"]) for a in s.get("attributes", [])},
                        })  # fmt: skip
    return encontrados


def _valor(v: dict):
    return next(iter(v.values())) if v else None


def cortes(spans: list[dict]) -> tuple[list, list]:
    """Las raíces (sin padre) y los huérfanos (su padre no está en la traza): [(servicio, nombre)]."""
    ids = {s["id"] for s in spans}
    raices = [(s["servicio"], s["nombre"]) for s in spans if not s["padre"]]
    huerfanos = [(s["servicio"], s["nombre"]) for s in spans if s["padre"] and s["padre"] not in ids]
    return raices, huerfanos


def esperar_traza(
    traza: str, servicios: set[str], *, nombres: frozenset[str] = frozenset(), segundos: float = 60
) -> list[dict]:
    """La traza, cuando ya está entera: spans de todos esos servicios, alguno con cada nombre de `nombres`, una sola
    raíz y ningún huérfano. Cada proceso exporta sus spans por lotes (cada medio segundo) y por su cuenta, y un span
    sale cuando termina: el de un hijo puede llegar al archivo antes que el de su padre, que termina después. Si al
    cabo de `segundos` no está entera, devuelve lo que haya, y las comprobaciones del test dicen qué falta."""
    fin = time.monotonic() + segundos
    while True:
        spans = spans_de(traza) if Path(CONTEXTO["trazas"]).exists() else []
        raices, huerfanos = cortes(spans)
        entera = (
            servicios <= {s["servicio"] for s in spans}
            and nombres <= {s["nombre"] for s in spans}
            and len(raices) == 1
            and not huerfanos
        )
        if entera or time.monotonic() > fin:
            return spans
        time.sleep(0.5)


def arbol_entero(spans: list[dict]) -> None:
    """Cada span cuelga de otro de la MISMA traza, salvo la raíz: nada se ha cortado por el camino."""
    raices, huerfanos = cortes(spans)
    assert len(raices) == 1 and not huerfanos, (raices, huerfanos)


def padre_de(spans: list[dict], hijo: dict) -> dict:
    return next(s for s in spans if s["id"] == hijo["padre"])


def traza_de(respuesta: httpx.Response) -> str:
    return respuesta.headers["traceresponse"].split("-")[1]  # 00-<trace_id>-<span_id>-01


def logs(proceso: str) -> list[dict]:
    lineas = (Path(CONTEXTO["logs"]) / f"{proceso}.log").read_text().splitlines()
    return [json.loads(x) for x in lineas if x.startswith("{")]


def texto(pdf: bytes) -> str:
    documento = pypdfium2.PdfDocument(io.BytesIO(pdf))
    return " ".join(p.get_textpage().get_text_range() for p in documento).replace("\r\n", " ").replace("\n", " ")


# ── La SPA ──
@pytest.fixture(scope="module")
def spa():
    with httpx.Client(base_url=CONTEXTO["web"], timeout=30, trust_env=False) as c:
        r = c.post("/api/v1/auth/login/", json=CONTEXTO["usuario"])
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = f"Bearer {r.json()['access']}"
        yield c


def primero(r: httpx.Response) -> dict:
    """El primer elemento de una lista de la API (paginada o no)."""
    datos = r.json()
    return (datos["results"] if isinstance(datos, dict) else datos)[0]


@pytest.fixture(scope="module")
def hogar(spa) -> int:
    return primero(spa.get("/api/v1/hogares/"))["id"]


def tendencia(spa, hogar) -> dict:
    with httpx.Client(base_url=CONTEXTO["estadisticas_api"], headers=dict(spa.headers), trust_env=False) as c:
        r = c.get(f"/estadisticas/v1/hogares/{hogar}/tendencia", params={"meses": 2})
    assert r.status_code == 200, r.text
    return {m["mes"]: m for m in r.json()["meses"]}


# ── 1. Kafka ──
def test_kafka_un_movimiento_llega_a_estadisticas_en_la_misma_traza(spa, hogar):
    cuenta = primero(spa.get(f"/api/v1/hogares/{hogar}/cuentas/"))["id"]
    hoy = date.today()
    fin = time.monotonic() + 60
    while (antes := tendencia(spa, hogar).get(f"{hoy:%Y-%m}")) is None and time.monotonic() < fin:
        time.sleep(1)  # el seed también llega por Kafka: hasta que la proyección lo tiene
    nuevo = {"fecha": f"{hoy:%Y-%m-%d}", "importe": "-12.34", "concepto": "E2E", "cuenta": cuenta}
    r = spa.post(f"/api/v1/hogares/{hogar}/movimientos/", json=nuevo)
    assert r.status_code == 201, r.text
    fin = time.monotonic() + 60
    while time.monotonic() < fin:
        despues = tendencia(spa, hogar)[f"{hoy:%Y-%m}"]
        if float(despues["gastos"]) == pytest.approx(float(antes["gastos"]) + 12.34):
            break
        time.sleep(1)
    else:
        pytest.fail(f"El movimiento no llega a estadísticas: {antes} → {despues}")

    spans = esperar_traza(
        traza_de(r),
        {"gastos-web", "gastos-relay", "estadisticas-consumidor"},
        nombres=frozenset({"publish gastos.movimientos", "process gastos.movimientos"}),
    )
    arbol_entero(spans)
    [publicar] = [s for s in spans if s["nombre"] == "publish gastos.movimientos"]
    [procesar] = [s for s in spans if s["nombre"] == "process gastos.movimientos"]
    assert publicar["servicio"] == "gastos-relay" and procesar["servicio"] == "estadisticas-consumidor"
    assert procesar["padre"] == publicar["id"]  # el consumidor cuelga de la publicación del relay
    assert procesar["atributos"]["estadisticas.resultado"] == "guardado"


# ── 2. gRPC + REST en nombre de la persona ──
def test_vista_previa_por_grpc_con_las_estadisticas_en_nombre_de_la_persona(spa, hogar):
    r = spa.get(f"/api/v1/hogares/{hogar}/informes/{MES}/vista-previa/")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf", r.text[:300]
    assert CON_ESTADISTICAS in texto(r.content)

    traza = traza_de(r)
    spans = esperar_traza(traza, {"gastos-web", "maquetador", "estadisticas-interno"})
    arbol_entero(spans)
    [grpc] = [s for s in spans if s["servicio"] == "maquetador" and s["nombre"].endswith("/MaquetarInforme")]
    assert padre_de(spans, grpc)["servicio"] == "gastos-web"  # el span de cliente de gRPC de Django
    [interno] = [s for s in spans if s["servicio"] == "estadisticas-interno" and s["kind"] == 2]  # SERVER
    assert interno["atributos"]["gastos.camino"] == "rest-obo"
    assert interno["atributos"]["gastos.identidad.act"] == "gastos-backend"
    [agrupa] = [s for s in spans if s["nombre"] == "estadisticas resumen-informe"]
    assert agrupa["atributos"]["gastos.camino"] == "rest-obo"
    # El token exchange, en la misma traza: la llamada al token endpoint de Django desde Django
    assert any(s["servicio"] == "gastos-web" and "/api/oauth/token" in str(s["atributos"]) for s in spans)
    # Y en los logs JSON de estadísticas, la auditoría con el trace_id de esta traza
    auditoria = [x for x in logs("estadisticas-interno") if x["name"] == "estadisticas.auditoria"]
    assert any(x["trace_id"] == traza and "por el usuario" in x["message"] for x in auditoria)


# ── 3. REST M2M + RabbitMQ ──
def test_informe_por_la_cola_con_las_estadisticas_en_nombre_de_gastos_backend(spa, hogar):
    r = spa.post(f"/api/v1/hogares/{hogar}/informes/", json={"mes": MES})
    assert r.status_code == 202, r.text
    fin = time.monotonic() + 90
    while (pdf := spa.get(f"/api/v1/hogares/{hogar}/informes/{MES}/pdf/")).status_code != 200:
        assert time.monotonic() < fin, "El informe no llega"
        time.sleep(1)
    assert CON_ESTADISTICAS in texto(pdf.content)

    traza = traza_de(r)
    esperados = {"gastos-web", "gastos-worker", "estadisticas-interno", "gastos-relay", "maquetador-cola",
                 "gastos-informes-respuestas"}  # fmt: skip
    spans = esperar_traza(
        traza,
        esperados,
        nombres=frozenset(
            {"publish maquetador.encargos", "process maquetador.encargos", "process gastos.informes.respuestas"}
        ),
    )
    assert esperados <= {s["servicio"] for s in spans}
    arbol_entero(spans)
    [interno] = [s for s in spans if s["servicio"] == "estadisticas-interno" and s["kind"] == 2]
    assert (
        interno["atributos"]["gastos.camino"] == "rest-m2m"
        and not interno["atributos"]["gastos.identidad.en_nombre_de"]
    )
    [encargo] = [s for s in spans if s["nombre"] == "process maquetador.encargos"]
    assert padre_de(spans, encargo)["nombre"] == "publish maquetador.encargos"
    assert padre_de(spans, encargo)["servicio"] == "gastos-relay"
    [respuesta] = [s for s in spans if s["nombre"] == "process gastos.informes.respuestas"]
    assert padre_de(spans, respuesta)["servicio"] == "maquetador-cola"
    trabajo = encargo["atributos"]["messaging.message.conversation_id"]
    assert respuesta["atributos"]["messaging.message.conversation_id"] == trabajo
    # El trabajo_id en los logs JSON del maquetador y de Django, con el trace_id de esta traza
    por_proceso = defaultdict(list)
    for proceso in ("maquetador-cola", "gastos-relay", "gastos-informes-respuestas"):
        por_proceso[proceso] = [x for x in logs(proceso) if x.get("trabajo_id") == trabajo]
    assert any(x["trace_id"] == traza for x in por_proceso["maquetador-cola"]), por_proceso


# ── 4. Identidades que no son ──
def test_un_token_de_otra_audiencia_no_vale_en_estadisticas(spa, hogar):
    """El JWT de la SPA (audiencia gastos-api) contra el endpoint interno, con el certificado de gastos-backend: la
    conexión pasa (mTLS) y el token no (es de otra audiencia y de otro emisor)."""
    tls = Path(CONTEXTO["tls"]["backend"])
    contexto = ssl.create_default_context(cafile=tls / "ca.crt")
    contexto.load_cert_chain(tls / "tls.crt", tls / "tls.key")
    # El TLS como lo monta Django (TlsDeServicio): nuestra CA y el certificado de gastos-backend; directo, sin proxy
    with httpx.Client(verify=contexto, trust_env=False) as c:
        r = c.get(f"{CONTEXTO['interno']}/estadisticas/v1/interno/hogares/{hogar}/resumen-informe",
                  params={"mes": MES}, headers={"Authorization": spa.headers["Authorization"]})  # fmt: skip
    assert r.status_code == 401
    with pytest.raises(httpx.TransportError):  # sin certificado de cliente, el handshake no termina
        sin_certificado = ssl.create_default_context(cafile=tls / "ca.crt")
        httpx.get(f"{CONTEXTO['interno']}/estadisticas/v1/salud", verify=sin_certificado, trust_env=False)
