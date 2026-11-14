# usuarios/domain/services/destino_seguro.py — adónde se puede volver tras entrar (módulo 91)
from urllib.parse import urlsplit

MAXIMO = 500  # una ruta de la SPA
MAXIMO_AUTORIZAR = 2000  # ejercicio 3: una petición de autorización entera (client_id, redirect_uri, scope, state…)


def destino_seguro(volver: str | None, *, autorizar: bool = False) -> str:
    """La ruta de la SPA a la que volver tras entrar ("/hogares/3/movimientos"). Solo rutas de Gastos: "//otra.com",
    "/\\otra.com", "https://otra.com" o "javascript:…" llevarían fuera (open redirect), y vuelven a "/".

    Y solo de la SPA: "/api/…" dejaría a la persona en un JSON, o empezaría el login otra vez al terminar (un bucle).
    La excepción es `autorizar` (ejercicio 3): la vuelta es la petición al authorization server, que sí es /api/.
    """
    maximo = MAXIMO_AUTORIZAR if autorizar else MAXIMO
    if not volver or len(volver) > maximo or not volver.startswith("/") or volver.startswith(("//", "/\\")):
        return "/"
    if not autorizar and (volver == "/api" or volver.startswith(("/api/", "/api?"))):
        return "/"
    if any(c == "\\" or ord(c) < 0x20 or ord(c) == 0x7F for c in volver):  # "\" y caracteres de control
        return "/"
    partes = urlsplit(volver)
    return "/" if partes.scheme or partes.netloc else volver
