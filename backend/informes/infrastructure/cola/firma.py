# informes/infrastructure/cola/firma.py — ejercicio 1 del 122: los encargos, firmados (JWS en una cabecera)
#
# El módulo confía en el broker autenticado (user_id validado por RabbitMQ). Firmar añade lo que el broker no da: que
# el encargo se pueda comprobar FUERA del broker y DESPUÉS (un mensaje guardado y reprocesado semanas más tarde, uno
# que cruza a un broker de otra organización, una auditoría que quiere no repudio) y que ni quien administra el broker
# pueda fabricarlo. Cuesta una clave por emisor y su JWKS en cada consumidor, y un mensaje más grande.
#
# La firma va SEPARADA del cuerpo, en la cabecera x-firma: un JWS compacto (RS256, con la clave de gastos-backend del
# 119 y su kid) cuyo contenido no es el cuerpo, sino su SHA-256 y lo que lo ata a ESE mensaje: el trabajo
# (correlation_id), el message_id, el tipo y la caducidad. El cuerpo se resume en su forma canónica (claves ordenadas,
# sin espacios): el outbox lo guarda en un jsonb, que no conserva el orden de las claves, así que los bytes que publica
# el relay no son los que vio quien firmó; la forma canónica sí es la misma.
import hashlib
import json
from datetime import datetime

import jwt

from core.infrastructure.identidad.claves_de_servicio import jwk_publica

TIPO = "gastos-encargo+jwt"
CABECERA = "x-firma"


def canonico(cuerpo: dict) -> bytes:
    return json.dumps(cuerpo, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def firmar(
    cuerpo: dict, propiedades: dict, tipo: str, *, clave: str, emisor: str, ahora: datetime, caduca: datetime
) -> str:
    claims = {
        "iss": emisor,
        "sub": propiedades["correlation_id"],
        "mid": propiedades["message_id"],
        "typ": tipo,
        "sha256": hashlib.sha256(canonico(cuerpo)).hexdigest(),
        "iat": int(ahora.timestamp()),
        "exp": int(caduca.timestamp()),
    }
    return jwt.encode(claims, clave, algorithm="RS256", headers={"typ": TIPO, "kid": jwk_publica(clave)["kid"]})
