# asistente/domain/vo/pagina_de_texto.py — el texto de una página de un documento (módulo 100b)
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PaginaDeTexto:
    """Lo que saca el extractor: el texto de una página (un PDF), o del documento entero en una sola "página" (Word,
    HTML). Las tablas, ya convertidas en filas `| a | b |` y en BLOQUES propios (separados por una línea en blanco),
    para que el troceado no las parta por la mitad."""

    numero: int
    texto: str
    con_ocr: bool = False  # la página era una imagen: su texto es de Tesseract (puede tener errores)
