# asistente/application/barrer_archivos_use_case/barrer_archivos_use_case.py (módulo 107)
"""El barrido: borra del almacenamiento lo que ya no señala ninguna fila. Borrar una conversación (o la retención)
borra sus archivos; pero la cascada de la base de datos no pasa por el almacenamiento: un hogar que se borra, o una
cuenta que se da de baja, se llevan sus conversaciones y sus documentos y dejan las fotos, los PDF y los CSV en S3,
sin nada que los enseñe ni los borre. Y un borrado que falló (queda en el log) tampoco se reintenta solo.

Recorre las carpetas del asistente (asistente/<hogar>/…, documentos/<hogar>/…) y borra lo que no está en uso. Solo lo
que tiene más de MARGEN: un archivo se guarda ANTES de que su fila exista (el adjunto se sube y luego se guarda el
mensaje; el CSV se exporta y luego se liga), y no hay que barrer lo que está a medio camino."""

import logging
from datetime import timedelta

from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos
from asistente.application.ports.i_archivos_en_uso import IArchivosEnUso
from core.application.ports.i_reloj import IReloj

logger = logging.getLogger(__name__)
CARPETAS = ("asistente", "documentos")  # las de IAlmacenDeArchivos.guardar en el asistente, con el hogar detrás
MARGEN = timedelta(days=1)


class BarrerArchivosUseCase:
    def __init__(self, *, almacen: IAlmacenDeArchivos, en_uso: IArchivosEnUso, reloj: IReloj):
        self.almacen, self.en_uso, self.reloj = almacen, en_uso, reloj

    def ejecutar(self) -> int:
        """Cuántos ha borrado."""
        antes_de = self.reloj.ahora() - MARGEN
        en_uso: dict[str, set[str]] = {}  # una consulta por hogar, no por archivo
        borrados = 0
        for carpeta in CARPETAS:
            for ruta, modificado in self.almacen.listar(carpeta):
                hogar = ruta.split("/")[1]
                if not hogar.isdigit():  # algo que no ha guardado el asistente: no es suyo, no se toca
                    logger.warning("Barrido: %s no es de ningún hogar; se deja", ruta)
                    continue
                if modificado > antes_de:
                    continue
                if hogar not in en_uso:
                    en_uso[hogar] = self.en_uso.del_hogar(int(hogar))
                if ruta in en_uso[hogar]:
                    continue
                try:
                    self.almacen.borrar(ruta)
                    borrados += 1
                except Exception:
                    logger.exception("Barrido: no se pudo borrar %s", ruta)
        if borrados:
            logger.info("Barrido: %s archivos sin fila que los señale, borrados", borrados)
        return borrados
