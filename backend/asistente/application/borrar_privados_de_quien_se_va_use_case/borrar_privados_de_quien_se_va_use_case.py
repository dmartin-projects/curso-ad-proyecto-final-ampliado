# asistente/application/borrar_privados_de_quien_se_va_use_case/borrar_privados_de_quien_se_va_use_case.py
"""Módulo 100b: los privados de quien sale de un hogar (o borra su cuenta).

Un privado solo lo ve y lo borra quien lo subió (ni el administrador: documento_del_hogar.py). Si esa persona ya no está
en el hogar, nadie puede verlo ni borrarlo, y el archivo y sus trozos se quedarían para siempre. Guardar datos
personales que ya no sirven a nadie va contra el RGPD (módulo 29), no solo contra el producto: se borran. Lo que
compartió con el hogar se queda (es del hogar). No es una acción de una persona: lo lanza un evento de hogares o el
borrado de la cuenta (sin Actor)."""

from asistente.application.borrar_privados_de_quien_se_va_use_case.dtos.borrar_privados_de_quien_se_va_input_dto import (
    BorrarPrivadosDeQuienSeVaInputDTO,
)
from asistente.application.borrar_privados_de_quien_se_va_use_case.i_borrar_privados_de_quien_se_va_use_case import (
    IBorrarPrivadosDeQuienSeVaUseCase,
)
from asistente.application.ports.i_almacen_de_archivos import IAlmacenDeArchivos
from asistente.application.ports.i_membresias import IMembresias
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento
from asistente.domain.exceptions.documento_no_encontrado_exception import DocumentoNoEncontradoException
from asistente.domain.repositories.i_documento_command_repository import IDocumentoCommandRepository
from asistente.domain.repositories.i_indice_de_documentos import IIndiceDeDocumentos
from core.application.ports.i_unidad_de_trabajo import IUnidadDeTrabajo


class BorrarPrivadosDeQuienSeVaUseCase(IBorrarPrivadosDeQuienSeVaUseCase):
    def __init__(
        self,
        *,
        documentos: IDocumentoCommandRepository,
        indice: IIndiceDeDocumentos,
        almacen: IAlmacenDeArchivos,
        membresias: IMembresias,
        uow: IUnidadDeTrabajo,
    ):
        self.documentos, self.indice, self.almacen = documentos, indice, almacen
        self.membresias, self.uow = membresias, uow

    def ejecutar(self, entrada: BorrarPrivadosDeQuienSeVaInputDTO) -> int:
        rutas = []
        for documento in self.documentos.privados_de(entrada.usuario_id):
            if not entrada.cuenta_borrada and self.membresias.hogar_de(entrada.usuario_id, documento.hogar_id):
                continue  # sigue en ese hogar: es suyo
            with self.uow:
                try:  # otra vez, bloqueado: puede haberlo borrado o compartido en este rato
                    documento = self.documentos.obtener(documento.hogar_id, documento.id, bloquear=True)
                except DocumentoNoEncontradoException:
                    continue
                if (
                    documento.visibilidad == VisibilidadDeDocumento.PRIVADO
                    and documento.subido_por_id == entrada.usuario_id
                ):
                    self.indice.borrar_documento(documento.id)
                    self.documentos.eliminar(documento)
                    rutas.append(documento.ruta)
        for ruta in rutas:
            self.almacen.borrar(ruta)  # después, como en borrar_documento: sin transacción, el archivo se queda
        return len(rutas)
