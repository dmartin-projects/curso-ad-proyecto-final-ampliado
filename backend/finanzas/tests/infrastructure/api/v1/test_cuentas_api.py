"""Ejercicio 1 del módulo 87, desde la API: la regla del borrado de cuentas, en su use case."""

import pytest

from conftest import CuentaFactory, MovimientoFactory
from finanzas.models import Cuenta

pytestmark = pytest.mark.django_db


def test_borrar_una_cuenta_con_movimientos_es_409(cliente, hogar_con_roles):
    hogar, roles = hogar_con_roles
    con, sin = CuentaFactory(hogar=hogar), CuentaFactory(hogar=hogar)
    MovimientoFactory(cuenta=con)
    c = cliente(roles["admin"])
    r = c.delete(f"/api/v1/hogares/{hogar.pk}/cuentas/{con.pk}/")
    assert r.status_code == 409 and r.json()["type"] == "cuenta_con_movimientos"
    assert c.delete(f"/api/v1/hogares/{hogar.pk}/cuentas/{sin.pk}/").status_code == 204
    assert list(Cuenta.objects.filter(hogar=hogar)) == [con]


@pytest.mark.parametrize("metodo", ["post", "patch"])
def test_dos_peticiones_a_la_vez_con_el_mismo_nombre_dan_400_no_500(cliente, hogar_con_roles, monkeypatch, metodo):
    # validate_nombre comprueba antes de guardar; la otra petición guarda "Común" justo después de esa comprobación
    from finanzas.infrastructure.api.v1.serializers.cuenta_serializer import CuentaSerializer

    hogar, roles = hogar_con_roles
    otra = CuentaFactory(hogar=hogar, nombre="Ahorro")
    monkeypatch.setattr(CuentaSerializer, "validate_nombre", lambda self, nombre: nombre)
    CuentaFactory(hogar=hogar, nombre="Común")
    c = cliente(roles["admin"])
    base = f"/api/v1/hogares/{hogar.pk}/cuentas/"
    if metodo == "post":
        r = c.post(base, {"nombre": "Común"}, format="json")
    else:
        r = c.patch(f"{base}{otra.pk}/", {"nombre": "Común"}, format="json")
    assert r.status_code == 400
    assert r.json()["errors"] == {"nombre": ["Ya hay una cuenta con ese nombre."]}
