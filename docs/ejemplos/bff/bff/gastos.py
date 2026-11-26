# bff/gastos.py — ejercicio 1 del 124: el mismo BFF delante de UNA pantalla de Gastos, la vista previa del informe
#
# El proveedor es el authorization server de Gastos (módulo 90) y la API, la de Django: el BFF es un cliente WEB
# (confidencial, con secreto) registrado con su redirect URI y solo gastos:leer (y openid), y publica una sola ruta.
# Todo lo demás de la SPA sigue como está (el access token en memoria y el refresh en su cookie, módulo 35): una
# pantalla no obliga a mover el login entero, y es la forma de empezar una migración al BFF sin un big bang.
#
#   manage.py crear_cliente_oauth "Gastos (BFF de la vista previa)" --tipo web --client-id gastos-bff \
#     --scopes "openid gastos:leer" --redirect-uri https://localhost:9100/bff/callback
#
# La vista previa con un gst_at_ (el token de este cliente) ya la acepta Django (ejercicio 3 del 123: AceptaOAuth y
# gastos:leer), y la sección de estadísticas sale en nombre de la persona: Django cambia ese token (token exchange).
from bff.bff import Ajustes

VISTA_PREVIA = r"^/api/v1/hogares/\d+/informes/\d{4}-\d{2}/vista-previa/$"


def ajustes_de_gastos(gastos: str, *, bff: str, secreto: str, client_id: str = "gastos-bff") -> Ajustes:
    """`gastos`: la URL de Django (la API y, en /api/oauth, el authorization server); `bff`: la del BFF."""
    return Ajustes(
        proveedor=f"{gastos}/api/oauth",
        proveedor_publico=f"{gastos}/api/oauth",
        api=gastos,
        client_id=client_id,
        secreto=secreto,
        redirect_uri=f"{bff}/bff/callback",
        scope="openid gastos:leer",  # openid: el ID token, para saber quién es (el gst_at_ es opaco)
        rutas=VISTA_PREVIA,  # nada más: el resto de la API, por donde siempre
        ruta_authorize="/authorize/",  # las rutas de django-oauth-toolkit (con barra al final)
        ruta_token="/token/",
        ruta_revoke="/revoke_token/",
    )
