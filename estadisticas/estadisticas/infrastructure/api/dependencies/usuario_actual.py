# estadisticas/infrastructure/api/dependencies/usuario_actual.py — quién llama: el JWT de Django (módulos 85 y 89)
#
# Autenticación con el MISMO JWT que emite Django: el servicio comprueba la firma con la pública de Django y saca el
# usuario del token, sin llamar a Django. Las claves (el JWKS de Django) se piden al composition root con Depends.
# Módulo 92: tampoco pregunta a Django si la sesión sigue abierta; las cerradas llegan por Kafka (gastos.sesiones).
from contextlib import AbstractAsyncContextManager
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool

from estadisticas.domain.repositories.i_sesion_cerrada_query_service import ISesionCerradaQueryService
from estadisticas.infrastructure import container

bearer = HTTPBearer(auto_error=False)


SesionesCerradas = Annotated[
    AbstractAsyncContextManager[ISesionCerradaQueryService], Depends(container.sesion_cerrada_query_service)
]


async def usuario_actual(
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    claves: Annotated[jwt.PyJWKClient, Depends(container.claves_jwt)],
    emisor: Annotated[str, Depends(container.emisor_jwt)],
    sesiones: SesionesCerradas,
) -> int:
    no_autenticado = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Credenciales no válidas", {"WWW-Authenticate": "Bearer"}
    )
    if credenciales is None:
        raise no_autenticado
    try:
        # La clave del kid que trae el token, del JWKS de Django (módulo 90). En el threadpool: con un kid nuevo,
        # PyJWKClient descarga el JWKS con urllib (síncrono), y aquí pararía el event loop mientras tanto
        clave = (await run_in_threadpool(claves.get_signing_key_from_jwt, credenciales.credentials)).key
        datos = jwt.decode(
            credenciales.credentials,
            clave,
            algorithms=["RS256"],  # SIEMPRE la lista explícita: nunca aceptar el algoritmo que diga el token
            audience="gastos-estadisticas",  # un token para otra API no sirve aquí
            issuer=emisor,
            options={"require": ["exp", "iss", "aud", "user_id", "token_type"]},
        )
    except jwt.PyJWKClientConnectionError as e:  # Django no contesta y no hay claves conocidas: no se sabe
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No se pueden comprobar las credenciales ahora") from e
    except jwt.PyJWTError as e:  # firma mala, caducado, mal formado, kid que el JWKS no tiene…
        raise no_autenticado from e
    if datos["token_type"] != "access":  # un refresh token no sirve para llamar a la API
        raise no_autenticado
    # Módulo 92: una sesión cerrada en Gastos (el logout, «Cerrar las demás», la contraseña cambiada) llega por
    # Kafka (gastos.sesiones) y sus access tokens dejan de valer aquí, sin esperar a los 10 minutos de su vida
    if sid := datos.get("sid"):
        async with sesiones as s:  # su transacción, solo para esta comprobación
            cerrada = await s.cerrada(str(sid))
        if cerrada:
            raise no_autenticado
    return int(datos["user_id"])
