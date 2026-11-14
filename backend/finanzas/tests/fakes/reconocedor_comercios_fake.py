# finanzas/tests/fakes/reconocedor_comercios_fake.py — IReconocedorComercios en memoria (módulos 70, 87 y 88)
from collections import Counter

from core.domain.services.normalizacion import normalizar
from finanzas.application.ports.i_reconocedor_comercios import IReconocedorComercios


class ReconocedorComerciosFake(IReconocedorComercios):
    """Reconoce por "el nombre conocido está dentro del texto", entre los comercios de ESE hogar. La categoría
    habitual sale de los movimientos revisados del fake de movimientos, como en el ORM (por eso recibe los otros
    dos fakes). Los comercios del constructor son del hogar `hogar_id`."""

    def __init__(self, movimientos=None, categorias=None, hogar_id=None, **comercios: int):  # mercadona=100
        self._comercios: dict[int | None, dict[str, tuple[int, str]]] = {
            hogar_id: {normalizar(nombre): (pk, nombre.capitalize()) for nombre, pk in comercios.items()}
        }
        self._movimientos, self._categorias = movimientos, categorias
        self.creados: list[str] = []

    def reconocer(self, hogar_id, texto):
        normalizado = normalizar(texto)
        del_hogar = self._comercios.get(hogar_id, {})
        return next((pk for nombre, (pk, _) in del_hogar.items() if nombre and nombre in normalizado), None)

    # ── Módulo 88 ──
    def reconocer_o_crear(self, hogar_id, nombre, nif=""):
        if not normalizar(nombre):
            return None
        del_hogar = self._comercios.setdefault(hogar_id, {})
        if (pk := self.reconocer(hogar_id, nombre)) is not None:
            return pk, next(n for p, n in del_hogar.values() if p == pk)
        pk = 1000 + len(self.creados)
        del_hogar[normalizar(nombre)] = (pk, nombre.strip())
        self.creados.append(nombre.strip())
        return pk, nombre.strip()

    def categoria_habitual(self, hogar_id, comercio_id, sugerida=""):
        if comercio_id is not None and self._movimientos is not None:
            veces = Counter(
                m.categoria_id
                for m in self._movimientos.todos()
                if m.hogar_id == hogar_id and m.comercio_id == comercio_id and m.categoria_id and m.revisado
            )
            if veces:
                return min(veces, key=lambda c: (-veces[c], c))  # la más usada; a igualdad, la de id menor
        if sugerida and self._categorias is not None:
            return next(
                (c.id for c in self._categorias.del_hogar(hogar_id) if c.nombre.lower() == sugerida.lower()), None
            )
        return None
