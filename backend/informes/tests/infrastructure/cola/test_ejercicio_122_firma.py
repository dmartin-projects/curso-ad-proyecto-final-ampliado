"""Ejercicio 1 del 122, del lado de Django: con INFORMES_FIRMAR_ENCARGOS, cada encargo lleva en x-firma un JWS de
gastos-backend que ata el cuerpo (su forma canónica: sobrevive al jsonb del outbox) y el mensaje. Lo comprueba el
maquetador (maquetador/tests/infrastructure/cola/test_ejercicio_122_firma.py)."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from django.conf import settings

from core.infrastructure.identidad.claves_de_servicio import jwk_publica
from eventos.infrastructure import container as eventos
from eventos.models import EventoPendiente
from informes.domain.read_models.datos_del_informe import DatosDelInforme, ResumenDelInforme
from informes.domain.vo.encargo_de_maquetacion import EncargoDeMaquetacion, Entrega
from informes.infrastructure.cola import firma
from informes.infrastructure.cola.encargos_por_outbox import EncargosPorOutbox

AHORA = datetime.now(UTC)


@pytest.mark.django_db(transaction=True)
def test_el_encargo_firmado_se_comprueba_con_la_publica_de_gastos_backend():
    from django.db import transaction

    clave = settings.CLIENTE_DE_SERVICIO["clave"]
    datos = DatosDelInforme("Casa", ResumenDelInforme(AHORA.date().replace(day=1), 0, 0, 0, None, (), ()), ())
    trabajo = "6f1c2a7e-2b9d-4c3e-9a51-0d6c1b2e3f40"
    e = EncargoDeMaquetacion(trabajo, 1, datos, AHORA, Entrega("https://s3/x", "k"), AHORA + timedelta(minutes=10))
    EventoPendiente.objects.all().delete()
    with transaction.atomic():
        EncargosPorOutbox(eventos.outbox(), firma_con=("gastos-backend", clave)).encargar(e)

    fila = EventoPendiente.objects.get()  # leído del jsonb: otro orden de claves que el que se firmó
    jws = fila.propiedades["headers"][firma.CABECERA]
    publica = jwt.PyJWK(jwk_publica(clave)).key
    claims = jwt.decode(jws, publica, algorithms=["RS256"])
    assert jwt.get_unverified_header(jws) == {
        "alg": "RS256",
        "typ": "gastos-encargo+jwt",
        "kid": jwk_publica(clave)["kid"],
    }
    assert (claims["iss"], claims["sub"], claims["mid"]) == ("gastos-backend", trabajo, f"{trabajo}.1")
    publicado = json.dumps(fila.valor, separators=(",", ":")).encode()  # lo que publica el relay
    canon = json.dumps(json.loads(publicado), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    assert claims["sha256"] == hashlib.sha256(canon).hexdigest()
    EventoPendiente.objects.all().delete()


def test_sin_el_ajuste_no_se_firma():
    from informes.infrastructure import container

    assert settings.INFORMES_FIRMAR_ENCARGOS is False and container._encargos().firma_con is None
