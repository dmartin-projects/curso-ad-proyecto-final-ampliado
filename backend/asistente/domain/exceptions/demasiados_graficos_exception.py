# asistente/domain/exceptions/demasiados_graficos_exception.py (módulo 97)
from asistente.domain.bo.grafico_fijado import MAX_POR_HOGAR
from core.domain.exceptions.dominio_exception import DominioException


class DemasiadosGraficosException(DominioException):
    """El dashboard ya tiene todos los gráficos fijados que caben: un 409, como cualquier regla del estado actual."""

    codigo = "demasiados_graficos"
    mensaje = f"El dashboard ya tiene {MAX_POR_HOGAR} gráficos fijados: quita uno para fijar otro."
