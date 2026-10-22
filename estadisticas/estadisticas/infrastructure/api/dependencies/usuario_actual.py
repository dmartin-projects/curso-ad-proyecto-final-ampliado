# estadisticas/infrastructure/api/dependencies/usuario_actual.py — quién llama: el JWT de Django (módulos 85 y 89)
#
# Autenticación con el MISMO JWT que emite Django: el servicio comprueba la firma con la pública de Django y saca el
# usuario del token, sin llamar a Django. Las claves (el JWKS de Django) se piden al composition root con Depends.
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from estadisticas.infrastructure import container
from estadisticas.infrastructure.security.claves_de_django import ClavesDeDjango

bearer = HTTPBearer(auto_error=False)


def usuario_actual(
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    claves: Annotated[ClavesDeDjango, Depends(container.claves_jwt)],
    emisor: Annotated[str, Depends(container.emisor_jwt)],
) -> int:
    no_autenticado = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Credenciales no válidas", {"WWW-Authenticate": "Bearer"}
    )
    if credenciales is None:
        raise no_autenticado
    try:
        # la clave del kid que trae el token, del JWKS de Django (módulo 90)
        clave = claves.get_signing_key_from_jwt(credenciales.credentials).key
        datos = jwt.decode(
            credenciales.credentials,
            clave,
            algorithms=["RS256"],  # SIEMPRE la lista explícita: nunca aceptar el algoritmo que diga el token
            audience="gastos-estadisticas",  # un token para otra API no sirve aquí
            issuer=emisor,
            options={"require": ["exp", "iss", "aud", "user_id", "token_type"]},
        )
    except jwt.PyJWTError as e:  # firma mala, caducado, mal formado, kid que el JWKS no tiene…
        raise no_autenticado from e
    if datos["token_type"] != "access":  # un refresh token no sirve para llamar a la API
        raise no_autenticado
    return int(datos["user_id"])
