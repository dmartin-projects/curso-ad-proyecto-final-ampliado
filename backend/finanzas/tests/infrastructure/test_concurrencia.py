"""Lo que se decide LEYENDO y se escribe después, con dos peticiones a la vez (módulos 87 y 88). Con PostgreSQL de verdad
y dos hilos, cada uno con su conexión; un retraso en el hueco entre leer y escribir hace que la carrera salga siempre.

La regla de los dos niveles de categorías (el padre es raíz, la que se cuelga no tiene hijas): dos peticiones a la vez
la cumplirían cada una con lo que leyó y dejarían tres niveles entre las dos. El repositorio bloquea el árbol del
hogar hasta el commit (bloquear_arbol)."""

import threading
import time

import pytest
from django.db import connection

from conftest import CategoriaFactory, HogarFactory
from finanzas.application.modificar_categoria_use_case.dtos.modificar_categoria_input_dto import (
    ModificarCategoriaInputDTO,
)
from finanzas.domain.exceptions.demasiados_niveles_exception import DemasiadosNivelesException
from finanzas.infrastructure import container
from finanzas.infrastructure.database.models.categoria_model import Categoria as CategoriaModel
from finanzas.infrastructure.database.repositories.categoria_command_repository_orm import (
    CategoriaCommandRepositoryORM,
)
from finanzas.tests.fakes.mundo import actor


@pytest.mark.django_db(transaction=True)
def test_dos_cambios_de_padre_a_la_vez_no_dejan_tres_niveles(mocker):
    hogar = HogarFactory()
    x, y, z = (CategoriaFactory(hogar=hogar, nombre=n) for n in ("X", "Y", "Z"))  # las tres, raíces
    dentro, resultados = threading.Event(), {}
    guardar = CategoriaCommandRepositoryORM.guardar

    def guardar_y_esperar(self, categoria):
        guardar(self, categoria)
        if categoria.id == x.pk:  # A ya ha comprobado y guardado, pero aún no ha hecho commit
            dentro.set()
            time.sleep(0.5)  # el hueco en el que B, sin bloqueo, leería "Y no tiene hijas"

    mocker.patch.object(CategoriaCommandRepositoryORM, "guardar", guardar_y_esperar)

    def mover(nombre, categoria, padre):
        try:
            container.modificar_categoria().ejecutar(
                ModificarCategoriaInputDTO(hogar.pk, actor(), categoria.pk, {"padre_id": padre.pk})
            )
            resultados[nombre] = "ok"
        except DemasiadosNivelesException:
            resultados[nombre] = "tres niveles"
        finally:
            connection.close()

    a = threading.Thread(target=mover, args=("A", x, y))  # X bajo Y
    b = threading.Thread(target=mover, args=("B", y, z))  # Y bajo Z
    a.start()
    assert dentro.wait(5)
    b.start()
    a.join(10)
    b.join(10)

    assert resultados == {"A": "ok", "B": "tres niveles"}  # B esperó al commit de A, y ya vio a X debajo de Y
    padres = dict(CategoriaModel.objects.filter(hogar=hogar).values_list("nombre", "padre__nombre"))
    assert padres == {"X": "Y", "Y": None, "Z": None}


@pytest.mark.django_db(transaction=True)
def test_dos_extractos_solapados_a_la_vez_concilian_el_gasto_una_sola_vez(mocker):
    """Módulo 88: conciliar decide con lo leído (los que aún no tienen huella) y escribe después. Sin bloquear, los dos
    extractos lo ven libre, los dos creen que lo han conciliado y gana la última huella."""
    from conftest import CuentaFactory, MovimientoFactory
    from finanzas.application.conciliar_movimientos_use_case.dtos.conciliar_movimientos_input_dto import (
        ConciliarMovimientosInputDTO,
    )
    from finanzas.infrastructure.database.models.movimiento_model import Movimiento as MovimientoModel
    from finanzas.infrastructure.database.repositories.movimiento_command_repository_orm import (
        MovimientoCommandRepositoryORM,
    )

    cuenta = CuentaFactory()
    gasto = MovimientoFactory(cuenta=cuenta)
    dentro, conciliados = threading.Event(), {}
    obtener_varios = MovimientoCommandRepositoryORM.obtener_varios

    def leer_y_esperar(self, *args, **kwargs):
        leidos = obtener_varios(self, *args, **kwargs)
        if threading.current_thread().name == "A":
            dentro.set()
            time.sleep(0.5)  # el hueco en el que B, sin bloqueo, también lo vería libre
        return leidos

    mocker.patch.object(MovimientoCommandRepositoryORM, "obtener_varios", leer_y_esperar)

    def conciliar(huella):
        try:
            entrada = ConciliarMovimientosInputDTO(cuenta.hogar_id, actor(), {gasto.pk: huella})
            conciliados[threading.current_thread().name] = container.conciliar_movimientos().ejecutar(entrada)
        finally:
            connection.close()

    a = threading.Thread(target=conciliar, args=("a" * 64,), name="A")
    b = threading.Thread(target=conciliar, args=("b" * 64,), name="B")
    a.start()
    assert dentro.wait(5)
    b.start()
    a.join(10)
    b.join(10)

    assert conciliados == {"A": [gasto.pk], "B": []}  # B esperó, y ya lo vio conciliado
    fila = MovimientoModel.objects.get(pk=gasto.pk)
    assert (fila.huella, fila.version) == ("a" * 64, gasto.version + 1)  # y la versión sube: un If-Match viejo, 412
