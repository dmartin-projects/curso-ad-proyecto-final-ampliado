"""Las importaciones de todos los hogares (módulos 79 y 88)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from backoffice.tests.infrastructure.api.v1.conftest import URL
from conftest import CuentaFactory
from core.models import RegistroAuditoria
from importaciones.models import Importacion

pytestmark = pytest.mark.django_db


def test_detener_una_importacion_parada_para_poder_deshacerla(soporte):
    cuenta = CuentaFactory()

    def importacion(huella, hace_minutos):
        imp = Importacion.objects.create(
            hogar=cuenta.hogar, cuenta=cuenta, archivo=f"importaciones/{huella}.csv", nombre_original="e.csv",
            formato="csv", huella_archivo=huella.ljust(64, "0"), estado=Importacion.Estado.IMPORTANDO,
        )  # fmt: skip
        Importacion.objects.filter(pk=imp.pk).update(actualizado=timezone.now() - timedelta(minutes=hace_minutos))
        return imp

    parada, viva = importacion("a", 45), importacion("b", 2)
    assert [i["id"] for i in soporte.get(URL + "importaciones/", {"parada": "true"}).data["results"]] == [parada.pk]

    r = soporte.post(URL + f"importaciones/{viva.pk}/detener/")
    assert r.status_code == 400 and "sigue avanzando" in r.data["errors"]["estado"][0]

    r = soporte.post(URL + f"importaciones/{parada.pk}/detener/")
    assert r.status_code == 200 and r.data["estado"] == "error"
    registro = RegistroAuditoria.objects.get(object_id=str(parada.pk))
    assert registro.usuario == soporte.usuario and registro.cambios["estado"] == ["importando", "error"]
    assert soporte.post(URL + f"importaciones/{parada.pk}/deshacer/").data["estado"] == "deshecha"
