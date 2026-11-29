"""IMembresiaCommandRepository en memoria (módulo 89)."""

from estadisticas.domain.bo.membresia import Membresia
from estadisticas.domain.repositories.i_membresia_command_repository import IMembresiaCommandRepository
from tests.fakes.memoria import Memoria


class MembresiaCommandRepositoryFake(IMembresiaCommandRepository):
    def __init__(self, memoria: Memoria):
        self.memoria = memoria

    async def guardar(self, membresia: Membresia) -> bool:
        clave = (membresia.hogar_id, membresia.usuario_id)
        actual = self.memoria.membresias.get(clave)
        if actual is not None and actual.version >= membresia.version:
            return False
        if self.memoria.borrados.get(("membresia", clave), 0) >= membresia.version:
            return False
        self.memoria.membresias[clave] = membresia
        return True

    async def eliminar(self, hogar_id: int, usuario_id: int, version: int) -> bool:
        clave = ("membresia", (hogar_id, usuario_id))
        self.memoria.borrados[clave] = max(self.memoria.borrados.get(clave, 0), version)
        actual = self.memoria.membresias.get((hogar_id, usuario_id))
        if actual is None or actual.version >= version:
            return False
        del self.memoria.membresias[(hogar_id, usuario_id)]
        return True

    async def vaciar(self) -> None:
        self.memoria.membresias.clear()
        self.memoria.borrados = {k: v for k, v in self.memoria.borrados.items() if k[0] != "membresia"}
