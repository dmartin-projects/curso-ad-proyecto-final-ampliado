# estadisticas/application/decorators/with_transaction.py — el método de un use case, en una transacción (módulo 89)
#
# En application y sin importar nada de infraestructura: solo usa el port, `self.uow`, que el use case recibe
# en su constructor (lo monta container.py). Leyendo el use case se ve qué operación es atómica.
import functools
from collections.abc import Awaitable, Callable


def with_transaction[**P, R](metodo: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    @functools.wraps(metodo)
    async def en_transaccion(*args: P.args, **kwargs: P.kwargs) -> R:
        async with args[0].uow:  # args[0] es self: el use case
            return await metodo(*args, **kwargs)

    return en_transaccion
