"""ClavesDelEmisor (módulo 119): el JWKS con caché, una recarga por kid desconocido cada 30 s y stale-if-error. Contra
un servidor HTTP de verdad en un puerto libre."""

import jwt
import pytest

from maquetador.infrastructure.security import claves_del_emisor
from maquetador.infrastructure.security.claves_del_emisor import ClavesDelEmisor
from tests.infrastructure.conftest import CLAVE, KID, jwks, nueva_clave, token  # (la fixture emisor, de conftest)


def test_la_clave_del_kid_y_la_cache(emisor):
    claves = ClavesDelEmisor(emisor.url)
    claves.clave(token())
    claves.clave(token())
    assert emisor.peticiones == 1


def test_un_kid_nuevo_recarga_pero_como_mucho_una_vez_cada_30_s(emisor, monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(claves_del_emisor.time, "monotonic", lambda: reloj[0])
    claves = ClavesDelEmisor(emisor.url)
    claves.clave(token())
    nueva = nueva_clave()
    emisor.conjunto = jwks((KID, CLAVE), ("rotada", nueva))  # el servidor rota: publica la nueva
    assert claves.clave(token(clave=nueva, kid="rotada"))  # se recoge en el acto
    assert emisor.peticiones == 2
    for _ in range(5):  # kids inventados justo después: ya se recargó hace menos de 30 s, no se vuelve a pedir
        with pytest.raises(jwt.PyJWKClientError):
            claves.clave(token(kid="inventado"))
    assert emisor.peticiones == 2
    reloj[0] += 31
    for _ in range(5):  # pasados los 30 s, una recarga (y solo una)
        with pytest.raises(jwt.PyJWKClientError):
            claves.clave(token(kid="inventado"))
    assert emisor.peticiones == 3


def test_si_el_emisor_cae_se_siguen_usando_las_ultimas(emisor):
    claves = ClavesDelEmisor(emisor.url)
    claves.clave(token())
    emisor.caido = True
    claves.jwk_set_cache.put(None)  # como si hubieran pasado los 5 minutos de la caché
    assert claves.clave(token())


def test_sin_claves_conocidas_y_el_emisor_caido_la_excepcion_sube(emisor):
    emisor.caido = True
    with pytest.raises(jwt.PyJWKClientConnectionError):
        ClavesDelEmisor(emisor.url).clave(token())
