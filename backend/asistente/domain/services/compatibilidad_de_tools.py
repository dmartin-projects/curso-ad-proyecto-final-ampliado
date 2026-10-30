# asistente/domain/services/compatibilidad_de_tools.py — ¿rompe a los clientes un cambio en las tools? (módulo 104)
"""Las tools del servidor MCP son una API pública: un IDE o un agente de otra empresa las llaman por su nombre y con
sus argumentos, sin pasar por nuestro código ni por nuestras evals. Las mismas reglas que una API REST versionada:

- COMPATIBLE: una tool nueva, un argumento nuevo OPCIONAL, un valor más en un enum, un límite más ancho, otra
  descripción (no rompe la llamada, pero cambia lo que hace el modelo del cliente: pasa por las evals).
- INCOMPATIBLE: quitar o renombrar una tool, quitar un argumento (con additionalProperties: false, mandarlo es un
  error), uno nuevo obligatorio, otro tipo, quitar un valor de un enum, un límite más estrecho.

Lo incompatible se hace con una tool NUEVA (`resumen_mes_v2`) y la vieja se queda, marcada como obsoleta en su
descripción, hasta que nadie la use. Aquí se comprueba solo el primer nivel de argumentos: lo que haya más adentro se
revisa en el diff del contrato, que es parte del pull request."""

from typing import Any

TIPO = ("type", "anyOf", "oneOf", "$ref", "format", "pattern", "items")
MINIMOS = ("minimum", "exclusiveMinimum", "minLength", "minItems")  # subirlos estrecha
MAXIMOS = ("maximum", "exclusiveMaximum", "maxLength", "maxItems")  # bajarlos estrecha


def cambios_incompatibles(publicado: dict[str, dict[str, Any]], actual: dict[str, dict[str, Any]]) -> list[str]:
    """`publicado` y `actual`: {nombre de la tool: su inputSchema}. Lo que rompería a un cliente, explicado."""
    problemas = []
    for nombre, antes in publicado.items():
        if nombre not in actual:
            problemas.append(f"{nombre}: ya no existe (un cliente que la llama falla). Déjala, marcada como obsoleta.")
            continue
        problemas += [f"{nombre}: {p}" for p in _argumentos(antes, actual[nombre])]
    return problemas


def _argumentos(antes: dict, despues: dict) -> list[str]:
    problemas = []
    props_antes, props_despues = antes.get("properties", {}), despues.get("properties", {})
    for arg, esquema in props_antes.items():
        if arg not in props_despues:
            problemas.append(f"el argumento '{arg}' ya no existe (quien lo manda recibe un error)")
            continue
        problemas += [f"'{arg}': {p}" for p in _argumento(esquema, props_despues[arg])]
    for arg in set(despues.get("required", ())) - set(antes.get("required", ())):
        problemas.append(f"'{arg}' es obligatorio y antes no lo era (o no existía): las llamadas de ayer fallan")
    if antes.get("additionalProperties", True) and despues.get("additionalProperties", True) is False:
        problemas.append("ya no acepta argumentos que no conoce (additionalProperties: false)")
    return problemas


def _argumento(antes: dict, despues: dict) -> list[str]:
    problemas = [f"cambia {clave}" for clave in TIPO if antes.get(clave) != despues.get(clave)]
    if quitados := set(antes.get("enum", ())) - set(despues.get("enum", antes.get("enum", ()))):
        problemas.append(f"ya no acepta {sorted(quitados)}")
    if "enum" in despues and "enum" not in antes:
        problemas.append("ahora solo acepta unos valores (enum)")
    for clave in MINIMOS:
        if clave in despues and (clave not in antes or despues[clave] > antes[clave]):
            problemas.append(f"{clave} más estrecho ({antes.get(clave)} → {despues[clave]})")
    for clave in MAXIMOS:
        if clave in despues and (clave not in antes or despues[clave] < antes[clave]):
            problemas.append(f"{clave} más estrecho ({antes.get(clave)} → {despues[clave]})")
    return problemas
