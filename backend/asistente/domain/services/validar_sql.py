# asistente/domain/services/validar_sql.py — lo que se comprueba ANTES de mandar una consulta (módulo 101)
"""Defensa en profundidad: la que de verdad protege es la base de datos (un rol que solo lee, Row Level Security,
statement_timeout). Esto da al modelo un error claro y pronto, y descarta lo obviamente fuera de lugar; no es una
lista negra que pretenda cubrir todo el SQL (no se puede: siempre hay otra forma de escribirlo)."""

import re

from asistente.domain.exceptions.consulta_sql_exception import ConsultaSQLException

MAX_CARACTERES = 3000


def _fuera_de_comillas(sql: str) -> str:
    """El SQL con el contenido de cada texto ('…') e identificador entre comillas ("…") vaciado, para buscar «;» y
    comentarios solo donde separan o comentan de verdad. Un recorrido de izquierda a derecha, como el lexer de
    PostgreSQL: una expresión regular solo para los textos se confunde con "a'b" (una comilla simple dentro de un
    identificador) y deja pasar lo que va detrás. Lo que no sabe leer con seguridad, lo rechaza."""
    fuera, i, n = [], 0, len(sql)
    while i < n:
        c = sql[i]
        if c in "'\"":
            if (
                c == "'"
                and i > 0
                and sql[i - 1] in "eE"
                and (i == 1 or not (sql[i - 2].isalnum() or sql[i - 2] == "_"))
            ):
                raise ConsultaSQLException("Sin textos E'…' (con escapes de barra): usa '…' normales.")
            fin = i + 1
            while True:
                fin = sql.find(c, fin)
                if fin == -1:
                    raise ConsultaSQLException("Hay unas comillas sin cerrar.")
                if fin + 1 < n and sql[fin + 1] == c:  # '' o "" dentro: una comilla escapada, sigue
                    fin += 2
                    continue
                break
            fuera.append(c + c)
            i = fin + 1
        elif c == "$":
            raise ConsultaSQLException("Sin «$» (textos con $$…$$ ni parámetros $1): escribe los valores entre '…'.")
        else:
            fuera.append(c)
            i += 1
    return "".join(fuera)


def validar_sql(sql: str) -> str:
    """El SQL limpio (sin el ";" final), o ConsultaSQLException con lo que el modelo tiene que corregir."""
    limpio = sql.strip().rstrip(";").strip()
    if not limpio:
        raise ConsultaSQLException("La consulta está vacía.")
    if len(limpio) > MAX_CARACTERES:
        raise ConsultaSQLException(f"La consulta es demasiado larga (más de {MAX_CARACTERES} caracteres).")
    sin_comillas = _fuera_de_comillas(limpio)  # el ";" de un texto o de un identificador no separa nada
    if ";" in sin_comillas:
        raise ConsultaSQLException("Una sola consulta: sin «;» en medio.")
    if "--" in sin_comillas or "/*" in sin_comillas:
        raise ConsultaSQLException("Sin comentarios en la consulta.")
    if not re.match(r"(?is)^(select|with)\b", limpio):
        raise ConsultaSQLException("Solo consultas de lectura: tiene que empezar por SELECT o WITH.")
    return limpio
