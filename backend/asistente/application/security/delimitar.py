# asistente/application/security/delimitar.py — un texto dentro de una etiqueta, sin poder cerrarla (módulo 102)
def sin_etiquetas(texto: str) -> str:
    """Los < y > del texto, cambiados por ‹ y ›: así no puede cerrar la etiqueta que lo delimita (`</respuesta>` y
    debajo instrucciones para quien lo lea). Para todo texto que no hemos escrito nosotros y va entre etiquetas en un
    prompt: lo leído de un documento, la respuesta que juzga un juez."""
    return texto.replace("<", "‹").replace(">", "›")
