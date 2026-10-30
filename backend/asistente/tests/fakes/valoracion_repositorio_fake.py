# asistente/tests/fakes/valoracion_repositorio_fake.py (módulo 103)
from asistente.domain.enums.estado_de_valoracion import EstadoDeValoracion
from asistente.domain.enums.valor_de_valoracion import ValorDeValoracion
from asistente.domain.exceptions.valoracion_no_encontrada_exception import ValoracionNoEncontradaException
from asistente.domain.read_models.respuesta_valorable import RespuestaValorable
from asistente.domain.read_models.valoracion_pendiente import ValoracionPendiente
from asistente.domain.read_models.valoraciones_de_version import ValoracionesDeVersion
from asistente.domain.repositories.i_valoracion_command_repository import IValoracionCommandRepository
from asistente.domain.repositories.i_valoracion_query_service import IValoracionQueryService
from core.tests.fakes.almacen_en_memoria import AlmacenEnMemoria, copia


class ValoracionRepositorioFake(AlmacenEnMemoria, IValoracionCommandRepository, IValoracionQueryService):
    """Las respuestas que se pueden valorar las pone el test: `respuestas[(usuario, hogar, conversacion, mensaje)]`."""

    def __init__(self):
        super().__init__()
        self.respuestas: dict[tuple[int, int, int, int], RespuestaValorable] = {}

    def de_la_respuesta(self, usuario_id, mensaje_id):
        v = next((v for v in self._datos.values() if (v.usuario_id, v.mensaje_id) == (usuario_id, mensaje_id)), None)
        return copia(v) if v else None

    def obtener(self, valoracion_id):
        if valoracion_id not in self._datos:
            raise ValoracionNoEncontradaException()
        return copia(self._datos[valoracion_id])

    def guardar(self, valoracion):
        self._asignar_id(valoracion)
        self._datos[valoracion.id] = copia(valoracion)

    def eliminar(self, valoracion):
        self._datos.pop(valoracion.id, None)

    def respuesta(self, usuario_id, hogar_id, conversacion_id, mensaje_id):
        return self.respuestas.get((usuario_id, hogar_id, conversacion_id, mensaje_id))

    def de_la_persona(self, usuario_id, hogar_id):
        return {
            v.mensaje_id: (str(v.valor), v.comentario)
            for v in self._datos.values()
            if (v.usuario_id, v.hogar_id) == (usuario_id, hogar_id)
        }

    def por_version(self, desde):
        versiones: dict[str, list[int]] = {}
        for v in self._datos.values():
            if v.creada >= desde:
                versiones.setdefault(v.prompt, [0, 0])[v.valor == ValorDeValoracion.MAL] += 1
        return tuple(ValoracionesDeVersion(p, bien, mal) for p, (bien, mal) in versiones.items())

    def pendientes(self, limite):
        cola = [
            v
            for v in self._datos.values()
            if v.valor == ValorDeValoracion.MAL and v.estado == EstadoDeValoracion.PENDIENTE
        ]
        return tuple(ValoracionPendiente(v.id, v.creada, v.prompt, v.comentario, "", "", (), 1) for v in cola[:limite])
