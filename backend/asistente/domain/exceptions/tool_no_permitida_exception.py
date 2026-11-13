# asistente/domain/exceptions/tool_no_permitida_exception.py — el modelo pide una tool en la última vuelta (módulo 94)
from asistente.domain.exceptions.peticion_llm_exception import PeticionLLMException


class ToolNoPermitidaException(PeticionLLMException):
    """La petición no dejaba llamar a tools (la última vuelta del agente: tool_choice "none") y el modelo lo ha
    intentado. Groq lo devuelve como un 400 tool_use_failed. No es que el proveedor esté caído ni culpa del modelo de
    reserva: es lo mismo que "pidió tools aunque no podía", y el agente lo trata igual (SIN_TERMINAR)."""
