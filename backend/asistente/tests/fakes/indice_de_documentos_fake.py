# asistente/tests/fakes/indice_de_documentos_fake.py (módulo 100b)
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.read_models.pasaje_de_documento import PasajeDeDocumento
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from asistente.domain.services.normalizar import sin_tildes


class IndiceDeDocumentosFake(IIndiceDeDocumentos):
    """En memoria, con el mismo filtro de permisos que el de PostgreSQL (lo comprueban los mismos tests de ataque)."""

    def __init__(self):
        self.trozos: dict = {}  # clave: dict con el trozo, su permiso, su vector y su modelo
        # Ejercicio 1: el tipo de cada documento (el de PostgreSQL lo mira con un JOIN); lo conecta el test
        self.tipo_de = lambda documento_id: None

    def huellas(self, documento_id):
        return {
            c: (f["trozo"].huella, f["modelo"])
            for c, f in self.trozos.items()
            if f["trozo"].documento_id == documento_id
        }

    def guardar(self, hogar_id, visibilidad, propietario_id, trozos, vectores, modelo):
        for n, t in enumerate(trozos):
            self.trozos[t.clave] = {
                "trozo": t,
                "hogar_id": hogar_id,
                "visibilidad": visibilidad,
                "propietario_id": propietario_id,
                "vector": vectores[n] if vectores is not None else None,
                "modelo": modelo if vectores is not None else "",
            }

    def borrar(self, claves):
        for c in claves:
            self.trozos.pop(c, None)

    def borrar_documento(self, documento_id):
        self.borrar([c for c, f in self.trozos.items() if f["trozo"].documento_id == documento_id])

    def cambiar_permisos(self, documento_id, visibilidad, propietario_id):
        for f in self.trozos.values():
            if f["trozo"].documento_id == documento_id:
                f["visibilidad"], f["propietario_id"] = visibilidad, propietario_id

    def _visibles(self, lector, tipo=None):
        return [
            f
            for f in self.trozos.values()
            if f["hogar_id"] == lector.hogar_id
            and (tipo is None or self.tipo_de(f["trozo"].documento_id) == tipo)
            and (f["visibilidad"] == VisibilidadDeDocumento.HOGAR or f["propietario_id"] == lector.usuario_id)
        ]

    def hay(self, lector):
        return bool(self._visibles(lector))

    def buscar_por_texto(self, lector, consulta, limite, tipo=None):
        palabras = set(sin_tildes(consulta).split())
        puntos = [
            (len(palabras & set(sin_tildes(f["trozo"].para_indexar).split())), f["trozo"])
            for f in self._visibles(lector, tipo)
        ]
        mejores = sorted([x for x in puntos if x[0]], key=lambda x: (-x[0], x[1].clave))[:limite]
        return [_pasaje(t, p) for p, t in mejores]

    def buscar_por_vector(self, lector, vector, modelo, limite, tipo=None):
        puntos = [
            (sum(a * b for a, b in zip(f["vector"], vector, strict=True)), f["trozo"])
            for f in self._visibles(lector, tipo)
            if f["vector"] is not None and f["modelo"] == modelo
        ]
        return [_pasaje(t, p) for p, t in sorted(puntos, key=lambda x: (-x[0], x[1].clave))[:limite]]


def _pasaje(t, puntos) -> PasajeDeDocumento:
    return PasajeDeDocumento(t.clave, t.documento_id, t.nombre, t.pagina, t.texto, float(puntos))
