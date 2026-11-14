# asistente/infrastructure/cache/control_de_analisis_en_cache.py — IControlDeAnalisis con la caché (ejercicios del 105)
"""En la caché de Django: Redis en producción, compartida por la API y los workers de Celery.

- El cerrojo, con `add` (atómico: si la clave existe, no la pisa y devuelve False) y caducidad igual al `time_limit`
  de la tarea: si el worker muere a mitad, el cerrojo se va solo. Su valor es la tarea: la misma tarea otra vez (un
  reintento de red del mismo POST) no es "otro análisis"; al empezar la tarea se renueva (pudo esperar en la cola); y
  se suelta solo si sigue siendo suyo. Mirar y borrar son dos operaciones (la caché de Django no tiene un "borra si
  vale X"): entre las dos cabe otro análisis que llega justo al caducar, una ventana de milisegundos.
- La cancelación, una marca con la persona en la clave: nadie puede cancelar el análisis de otro aunque sepa su id."""

from django.core.cache import cache

from asistente.application.ports.i_control_de_analisis import IControlDeAnalisis

DURA = 300  # el time_limit de la tarea analizar_mes


class ControlDeAnalisisEnCache(IControlDeAnalisis):
    def empezar(self, usuario_id, hogar_id, tarea):
        clave = _en_curso(usuario_id, hogar_id)
        return cache.add(clave, tarea, timeout=DURA) or cache.get(clave) == tarea

    def renovar(self, usuario_id, hogar_id, tarea):
        cache.set(_en_curso(usuario_id, hogar_id), tarea, timeout=DURA)

    def terminar(self, usuario_id, hogar_id, tarea):
        clave = _en_curso(usuario_id, hogar_id)
        if cache.get(clave) == tarea:
            cache.delete(clave)

    def cancelar(self, usuario_id, tarea):
        cache.set(f"asistente:analisis:cancelado:{usuario_id}:{tarea}", True, timeout=DURA)

    def cancelado(self, usuario_id, tarea):
        return bool(cache.get(f"asistente:analisis:cancelado:{usuario_id}:{tarea}"))


def _en_curso(usuario_id: int, hogar_id: int) -> str:
    return f"asistente:analisis:en_curso:{usuario_id}:{hogar_id}"
