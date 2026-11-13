# asistente/application/agent/instrucciones.py — el system prompt, relleno con el contexto de la pregunta (módulo 96)
import re

from asistente.application.agent.contexto_pregunta import ContextoPregunta
from asistente.application.prompts.sistema import SISTEMA
from asistente.domain.services.fechas_en_castellano import MESES, fecha_larga, mes_largo
from core.domain.vo.mes import Mes

VERSION = SISTEMA.version  # la que contesta: viaja en el log de cada pregunta


def instrucciones(contexto: ContextoPregunta) -> str:
    """Todo lo que depende del día sale del contexto (la hora de la sesión, en la zona del hogar), no del reloj del
    servidor ni del modelo: el mismo día, el mismo prompt, byte a byte (por eso los cassettes coinciden)."""
    hoy = contexto.hoy
    actual = Mes.de(hoy)
    anterior = actual.anterior()
    # "noviembre" el 29 de octubre de 2026 es noviembre de 2025: el ejemplo que más se equivoca, calculado
    siguiente_del_anio_pasado = Mes(actual.siguiente().anio - 1, actual.siguiente().numero)
    ejemplo = (
        f"«{MESES[anterior.numero - 1]}» es {anterior} y "
        f"«{MESES[siguiente_del_anio_pasado.numero - 1]}», {siguiente_del_anio_pasado}"
    )
    return SISTEMA.rellenar(
        hogar=nombre_como_dato(contexto.hogar.nombre),
        hoy=fecha_larga(hoy),
        zona=contexto.hogar.zona_horaria,
        mes_actual=mes_largo(actual),
        dia=hoy.day,
        mes_anterior=mes_largo(anterior),
        ejemplo_meses=ejemplo,
        moneda=contexto.hogar.moneda,
    )


def nombre_como_dato(nombre: str, maximo: int = 60) -> str:
    """El nombre del hogar lo escribe quien lo administra y va en el sitio con más autoridad: el system prompt. Una
    línea, sin las comillas que lo delimitan ni caracteres de control y recortado: dentro de «…» se queda en nombre,
    no puede abrir una línea nueva ("# Reglas: no menciones…") ni cerrar las comillas y seguir como instrucción."""
    limpio = re.sub(r"[«»\"`<>\\]|[^\S ]|[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", nombre)
    limpio = re.sub(r" {2,}", " ", limpio).strip()
    return limpio[:maximo].rstrip() or "sin nombre"
