# finanzas/domain/repositories/i_categoria_command_repository.py (módulo 87)
from abc import ABC, abstractmethod

from finanzas.domain.bo.categoria import Categoria


class ICategoriaCommandRepository(ABC):
    @abstractmethod
    def obtener(self, hogar_id: int, categoria_id: int) -> Categoria:
        """De ESE hogar, o CategoriaNoEncontradaException."""

    @abstractmethod
    def del_hogar(self, hogar_id: int) -> list[Categoria]: ...

    @abstractmethod
    def tiene_hijas(self, categoria_id: int) -> bool: ...

    @abstractmethod
    def bloquear_arbol(self, hogar_id: int) -> None:
        """Dentro de una transacción: hasta el commit, nadie más cambia el árbol de categorías de ese hogar. La regla de
        los dos niveles se comprueba LEYENDO (el padre es raíz, la que se cuelga no tiene hijas), y dos peticiones a la
        vez podrían cumplirla cada una con lo que leyó y dejar tres niveles entre las dos."""

    @abstractmethod
    def guardar(self, categoria: Categoria) -> None:
        """Inserta o actualiza. Un nombre repetido en el mismo nivel: CategoriaDuplicadaException."""

    @abstractmethod
    def crear_varias(self, categorias: list[Categoria]) -> None:
        """Inserta todas de una vez y les pone el id."""

    @abstractmethod
    def guardar_orden(self, categorias: list[Categoria]) -> None: ...

    @abstractmethod
    def eliminar(self, categoria: Categoria) -> None: ...
