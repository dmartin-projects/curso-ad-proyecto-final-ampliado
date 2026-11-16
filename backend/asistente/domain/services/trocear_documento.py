# asistente/domain/services/trocear_documento.py — un documento del hogar, en trozos (módulo 100b)
"""Como la ayuda del 100, por la unidad natural del texto; aquí, la PÁGINA (lo que se cita: «D12·p3») y dentro de ella
el párrafo. Dos reglas que la ayuda no necesitaba:

- Una TABLA no se parte por la mitad si cabe (un precio sin su concepto no dice nada); si no cabe, se parte por filas
  y cada parte lleva la cabecera delante, para que «| 0,142 €/kWh |» siga sabiendo de qué columna es.
- Un trozo no salta de página: si saltara, su cita mentiría.

El extractor ya entrega cada tabla como un bloque propio de filas `| … |`, separado por líneas en blanco."""

from asistente.domain.vo.pagina_de_texto import PaginaDeTexto
from asistente.domain.vo.trozo_de_documento import TrozoDeDocumento

MAX_CARACTERES = 1200  # ~300 tokens, como la ayuda


def trocear_documento(documento_id: int, nombre: str, paginas: list[PaginaDeTexto]) -> list[TrozoDeDocumento]:
    trozos = []
    for pagina in paginas:
        bloques = []
        for bloque in [b.strip() for b in pagina.texto.split("\n\n") if b.strip()]:
            bloques += _partir_tabla(bloque) if _es_tabla(bloque) else _partir_parrafo(bloque)
        for parte, texto in enumerate(_juntar(bloques), start=1):
            trozos.append(TrozoDeDocumento(documento_id, nombre, pagina.numero, parte, texto))
    return trozos


def _es_tabla(bloque: str) -> bool:
    return all(linea.startswith("|") for linea in bloque.splitlines())


def _partir_tabla(tabla: str) -> list[str]:
    filas = tabla.splitlines()
    if len(tabla) <= MAX_CARACTERES:
        return [tabla]
    cabecera, partes, actual = filas[0], [], [filas[0]]
    for fila in filas[1:]:
        if len("\n".join([*actual, fila])) > MAX_CARACTERES and len(actual) > 1:
            partes.append("\n".join(actual))
            actual = [cabecera]
        actual.append(fila)
    return [*partes, "\n".join(actual)]


def _partir_parrafo(parrafo: str) -> list[str]:
    """Un párrafo enorme (un contrato con todo en un bloque, un OCR sin líneas en blanco): por frases."""
    if len(parrafo) <= MAX_CARACTERES:
        return [parrafo]
    partes, actual = [], ""
    for frase in parrafo.replace(". ", ".\n").splitlines():
        if actual and len(actual) + len(frase) + 1 > MAX_CARACTERES:
            partes.append(actual)
            actual = frase
        else:
            actual = f"{actual} {frase}" if actual else frase
    return [*partes, actual] if actual else partes


def _juntar(bloques: list[str]) -> list[str]:
    """Junta bloques enteros hasta el máximo: un bloque (un párrafo, una tabla o una parte de tabla con su cabecera)
    nunca se parte entre dos trozos; si no cabe en el actual, empieza uno nuevo."""
    trozos, actual = [], ""
    for b in bloques:
        if actual and len(actual) + len(b) + 2 > MAX_CARACTERES:
            trozos.append(actual)
            actual = b
        else:
            actual = f"{actual}\n\n{b}" if actual else b
    return [*trozos, actual] if actual else trozos
