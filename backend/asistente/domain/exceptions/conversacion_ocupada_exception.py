# asistente/domain/exceptions/conversacion_ocupada_exception.py (módulo 97)
from core.domain.exceptions.dominio_exception import DominioException


class ConversacionOcupadaException(DominioException):
    """Otra pregunta de esta conversación aún se está respondiendo (otra pestaña): un 409, antes de empezar."""

    codigo = "conversacion_ocupada"
    mensaje = "El asistente aún está respondiendo en esta conversación: espera a que termine."
