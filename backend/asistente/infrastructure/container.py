# asistente/infrastructure/container.py — composition root del asistente (módulos 93, 94, 95 y 97)
#
# El único sitio que decide QUÉ adapters se usan y con qué ajustes: el LLM (con su reserva), las tools con sus ports y
# el contexto de una pregunta. El resto recibe las piezas ya montadas; los tests pasan fakes y no llegan nunca aquí.
import functools
import logging
from collections.abc import Callable

from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from asistente.application.agent.agente import Agente
from asistente.application.agent.contexto_pregunta import ContextoPregunta
from asistente.application.agent.limites import Limites
from asistente.application.analizar_mes_use_case.analizar_mes_use_case import AnalizarMesUseCase
from asistente.application.analizar_mes_use_case.i_analizar_mes_use_case import IAnalizarMesUseCase
from asistente.application.asignar_plan_use_case.asignar_plan_use_case import AsignarPlanUseCase
from asistente.application.asignar_plan_use_case.i_asignar_plan_use_case import IAsignarPlanUseCase
from asistente.application.ayuda.buscador_de_ayuda import BuscadorDeAyuda
from asistente.application.barrer_archivos_use_case.barrer_archivos_use_case import BarrerArchivosUseCase
from asistente.application.borrar_documento_use_case.borrar_documento_use_case import BorrarDocumentoUseCase
from asistente.application.borrar_documento_use_case.i_borrar_documento_use_case import IBorrarDocumentoUseCase
from asistente.application.borrar_privados_de_quien_se_va_use_case.borrar_privados_de_quien_se_va_use_case import (
    BorrarPrivadosDeQuienSeVaUseCase,
)
from asistente.application.borrar_privados_de_quien_se_va_use_case.i_borrar_privados_de_quien_se_va_use_case import (
    IBorrarPrivadosDeQuienSeVaUseCase,
)
from asistente.application.cambiar_documento_use_case.cambiar_documento_use_case import CambiarDocumentoUseCase
from asistente.application.cambiar_documento_use_case.i_cambiar_documento_use_case import ICambiarDocumentoUseCase
from asistente.application.cancelar_analisis_use_case.cancelar_analisis_use_case import CancelarAnalisisUseCase
from asistente.application.cancelar_analisis_use_case.i_cancelar_analisis_use_case import ICancelarAnalisisUseCase
from asistente.application.chat.calculadora_de_graficos import CalculadoraDeGraficos
from asistente.application.compactar_conversacion_use_case.compactar_conversacion_use_case import (
    CompactarConversacionUseCase,
)
from asistente.application.compactar_conversacion_use_case.i_compactar_conversacion_use_case import (
    ICompactarConversacionUseCase,
)
from asistente.application.confirmar_propuesta_use_case.confirmar_propuesta_use_case import ConfirmarPropuestaUseCase
from asistente.application.confirmar_propuesta_use_case.i_confirmar_propuesta_use_case import (
    IConfirmarPropuestaUseCase,
)
from asistente.application.consultar_cuota_use_case.consultar_cuota_use_case import ConsultarCuotaUseCase
from asistente.application.consultar_cuota_use_case.i_consultar_cuota_use_case import IConsultarCuotaUseCase
from asistente.application.contar_hogares_sin_cuota_use_case.contar_hogares_sin_cuota_use_case import (
    ContarHogaresSinCuotaUseCase,
)
from asistente.application.contar_hogares_sin_cuota_use_case.i_contar_hogares_sin_cuota_use_case import (
    IContarHogaresSinCuotaUseCase,
)
from asistente.application.crear_carpeta_use_case.crear_carpeta_use_case import CrearCarpetaUseCase
from asistente.application.crear_carpeta_use_case.i_crear_carpeta_use_case import ICrearCarpetaUseCase
from asistente.application.crear_conversacion_use_case.crear_conversacion_use_case import CrearConversacionUseCase
from asistente.application.crear_conversacion_use_case.i_crear_conversacion_use_case import (
    ICrearConversacionUseCase,
)
from asistente.application.descartar_propuesta_use_case.descartar_propuesta_use_case import DescartarPropuestaUseCase
from asistente.application.descartar_propuesta_use_case.i_descartar_propuesta_use_case import (
    IDescartarPropuestaUseCase,
)
from asistente.application.documentos.buscador_de_documentos import BuscadorDeDocumentos
from asistente.application.eliminar_carpeta_use_case.eliminar_carpeta_use_case import EliminarCarpetaUseCase
from asistente.application.eliminar_carpeta_use_case.i_eliminar_carpeta_use_case import IEliminarCarpetaUseCase
from asistente.application.eliminar_conversacion_use_case.eliminar_conversacion_use_case import (
    EliminarConversacionUseCase,
)
from asistente.application.eliminar_conversacion_use_case.i_eliminar_conversacion_use_case import (
    IEliminarConversacionUseCase,
)
from asistente.application.exportar_mis_datos_use_case.exportar_mis_datos_use_case import ExportarMisDatosUseCase
from asistente.application.fijar_grafico_use_case.fijar_grafico_use_case import FijarGraficoUseCase
from asistente.application.fijar_grafico_use_case.i_fijar_grafico_use_case import IFijarGraficoUseCase
from asistente.application.indexar_ayuda_use_case.i_indexar_ayuda_use_case import IIndexarAyudaUseCase
from asistente.application.indexar_ayuda_use_case.indexar_ayuda_use_case import IndexarAyudaUseCase
from asistente.application.indexar_documento_use_case.i_indexar_documento_use_case import IIndexarDocumentoUseCase
from asistente.application.indexar_documento_use_case.indexar_documento_use_case import IndexarDocumentoUseCase
from asistente.application.informe_de_costes_use_case.i_informe_de_costes_use_case import IInformeDeCostesUseCase
from asistente.application.informe_de_costes_use_case.informe_de_costes_use_case import InformeDeCostesUseCase
from asistente.application.informe_de_valoraciones_use_case.i_informe_de_valoraciones_use_case import (
    IInformeDeValoracionesUseCase,
)
from asistente.application.informe_de_valoraciones_use_case.informe_de_valoraciones_use_case import (
    InformeDeValoracionesUseCase,
)
from asistente.application.listar_carpetas_use_case.i_listar_carpetas_use_case import IListarCarpetasUseCase
from asistente.application.listar_carpetas_use_case.listar_carpetas_use_case import ListarCarpetasUseCase
from asistente.application.listar_conversaciones_use_case.i_listar_conversaciones_use_case import (
    IListarConversacionesUseCase,
)
from asistente.application.listar_conversaciones_use_case.listar_conversaciones_use_case import (
    ListarConversacionesUseCase,
)
from asistente.application.listar_documentos_use_case.i_listar_documentos_use_case import IListarDocumentosUseCase
from asistente.application.listar_documentos_use_case.listar_documentos_use_case import ListarDocumentosUseCase
from asistente.application.listar_graficos_fijados_use_case.i_listar_graficos_fijados_use_case import (
    IListarGraficosFijadosUseCase,
)
from asistente.application.listar_graficos_fijados_use_case.listar_graficos_fijados_use_case import (
    ListarGraficosFijadosUseCase,
)
from asistente.application.listar_recuerdos_use_case.i_listar_recuerdos_use_case import IListarRecuerdosUseCase
from asistente.application.listar_recuerdos_use_case.listar_recuerdos_use_case import ListarRecuerdosUseCase
from asistente.application.modificar_carpeta_use_case.i_modificar_carpeta_use_case import IModificarCarpetaUseCase
from asistente.application.modificar_carpeta_use_case.modificar_carpeta_use_case import ModificarCarpetaUseCase
from asistente.application.modificar_conversacion_use_case.i_modificar_conversacion_use_case import (
    IModificarConversacionUseCase,
)
from asistente.application.modificar_conversacion_use_case.modificar_conversacion_use_case import (
    ModificarConversacionUseCase,
)
from asistente.application.obtener_conversacion_use_case.i_obtener_conversacion_use_case import (
    IObtenerConversacionUseCase,
)
from asistente.application.obtener_conversacion_use_case.obtener_conversacion_use_case import (
    ObtenerConversacionUseCase,
)
from asistente.application.obtener_documento_use_case.i_obtener_documento_use_case import IObtenerDocumentoUseCase
from asistente.application.obtener_documento_use_case.obtener_documento_use_case import ObtenerDocumentoUseCase
from asistente.application.obtener_estado_use_case.i_obtener_estado_use_case import IObtenerEstadoUseCase
from asistente.application.obtener_estado_use_case.obtener_estado_use_case import ObtenerEstadoUseCase
from asistente.application.olvidar_recuerdo_use_case.i_olvidar_recuerdo_use_case import IOlvidarRecuerdoUseCase
from asistente.application.olvidar_recuerdo_use_case.olvidar_recuerdo_use_case import OlvidarRecuerdoUseCase
from asistente.application.pedir_analisis_use_case.i_pedir_analisis_use_case import IPedirAnalisisUseCase
from asistente.application.pedir_analisis_use_case.pedir_analisis_use_case import PedirAnalisisUseCase
from asistente.application.ports.i_embeddings import IEmbeddings
from asistente.application.ports.i_estado_del_asistente import IEstadoDelAsistente
from asistente.application.ports.i_llm import ILLM
from asistente.application.ports.i_observador_agente import IObservadorAgente
from asistente.application.prompts.subagentes import ORQUESTADOR
from asistente.application.purgar_conversaciones_use_case.purgar_conversaciones_use_case import (
    PurgarConversacionesUseCase,
)
from asistente.application.quitar_grafico_use_case.i_quitar_grafico_use_case import IQuitarGraficoUseCase
from asistente.application.quitar_grafico_use_case.quitar_grafico_use_case import QuitarGraficoUseCase
from asistente.application.quitar_valoracion_use_case.i_quitar_valoracion_use_case import IQuitarValoracionUseCase
from asistente.application.quitar_valoracion_use_case.quitar_valoracion_use_case import QuitarValoracionUseCase
from asistente.application.responder_pregunta_use_case.i_responder_pregunta_use_case import (
    IResponderPreguntaUseCase,
)
from asistente.application.responder_pregunta_use_case.responder_pregunta_use_case import ResponderPreguntaUseCase
from asistente.application.revisar_valoracion_use_case.i_revisar_valoracion_use_case import IRevisarValoracionUseCase
from asistente.application.revisar_valoracion_use_case.revisar_valoracion_use_case import RevisarValoracionUseCase
from asistente.application.security.vigilante import Vigilante
from asistente.application.subagents.especialistas import ESPECIALISTAS
from asistente.application.subagents.instrucciones_de import instrucciones_de
from asistente.application.subagents.subagente import Subagente
from asistente.application.subir_documento_use_case.i_subir_documento_use_case import ISubirDocumentoUseCase
from asistente.application.subir_documento_use_case.subir_documento_use_case import SubirDocumentoUseCase
from asistente.application.tools.buscar_ayuda_tool import BuscarAyudaTool
from asistente.application.tools.buscar_en_conversaciones_tool import BuscarEnConversacionesTool
from asistente.application.tools.buscar_en_documentos_tool import BuscarEnDocumentosTool
from asistente.application.tools.buscar_movimientos_tool import BuscarMovimientosTool
from asistente.application.tools.comparar_con_ipc_tool import CompararConIpcTool
from asistente.application.tools.comparar_meses_tool import CompararMesesTool
from asistente.application.tools.consultar_sql_tool import ConsultarSQLTool
from asistente.application.tools.detalle_ticket_tool import DetalleTicketTool
from asistente.application.tools.dias_festivos_tool import DiasFestivosTool
from asistente.application.tools.estado_presupuestos_tool import EstadoPresupuestosTool
from asistente.application.tools.exportar_tool import ExportarTool
from asistente.application.tools.gasto_por_categoria_tool import GastoPorCategoriaTool
from asistente.application.tools.grafico_tool import GraficoTool
from asistente.application.tools.listar_categorias_tool import ListarCategoriasTool
from asistente.application.tools.listar_cuentas_tool import ListarCuentasTool
from asistente.application.tools.listar_miembros_tool import ListarMiembrosTool
from asistente.application.tools.olvidar_tool import OlvidarTool
from asistente.application.tools.prevision_fin_de_mes_tool import PrevisionFinDeMesTool
from asistente.application.tools.proponer_movimiento_tool import ProponerMovimientoTool
from asistente.application.tools.recordar_tool import RecordarTool
from asistente.application.tools.resumen_mes_tool import ResumenMesTool
from asistente.application.tools.subagente_tool import SubagenteTool
from asistente.application.tools.tendencia_tool import TendenciaTool
from asistente.application.tools.tipo_de_cambio_tool import TipoDeCambioTool
from asistente.application.tools.tool import Tool
from asistente.application.tools.tool_remota import ToolRemota
from asistente.application.tools.top_comercios_tool import TopComerciosTool
from asistente.application.valorar_respuesta_use_case.i_valorar_respuesta_use_case import IValorarRespuestaUseCase
from asistente.application.valorar_respuesta_use_case.valorar_respuesta_use_case import ValorarRespuestaUseCase
from asistente.application.ver_contexto_use_case.i_ver_contexto_use_case import IVerContextoUseCase
from asistente.application.ver_contexto_use_case.ver_contexto_use_case import VerContextoUseCase
from asistente.domain.exceptions.servicio_externo_no_disponible_exception import ServicioExternoNoDisponibleException
from asistente.domain.services.tokens import estimar_tokens_de_tool
from asistente.domain.vo.precio import Precio
from asistente.infrastructure.ayuda.fuente_de_ayuda_en_disco import FuenteDeAyudaEnDisco
from asistente.infrastructure.cache.control_de_analisis_en_cache import ControlDeAnalisisEnCache
from asistente.infrastructure.database.apagado import apagado_en_vigor
from asistente.infrastructure.database.repositories.archivos_en_uso_orm import ArchivosEnUsoORM
from asistente.infrastructure.database.repositories.carpeta_command_repository_orm import CarpetaCommandRepositoryORM
from asistente.infrastructure.database.repositories.consumo_query_service_orm import ConsumoQueryServiceORM
from asistente.infrastructure.database.repositories.consumo_repository_orm import ConsumoRepositoryORM
from asistente.infrastructure.database.repositories.conversacion_command_repository_orm import (
    ConversacionCommandRepositoryORM,
)
from asistente.infrastructure.database.repositories.conversacion_query_service_orm import ConversacionQueryServiceORM
from asistente.infrastructure.database.repositories.documento_command_repository_orm import (
    DocumentoCommandRepositoryORM,
)
from asistente.infrastructure.database.repositories.documento_query_service_orm import DocumentoQueryServiceORM
from asistente.infrastructure.database.repositories.grafico_fijado_command_repository_orm import (
    GraficoFijadoCommandRepositoryORM,
)
from asistente.infrastructure.database.repositories.grafico_fijado_query_service_orm import (
    GraficoFijadoQueryServiceORM,
)
from asistente.infrastructure.database.repositories.indice_de_ayuda_pg import IndiceDeAyudaPG
from asistente.infrastructure.database.repositories.indice_de_documentos_pg import IndiceDeDocumentosPG
from asistente.infrastructure.database.repositories.plan_del_hogar_repository_orm import PlanDelHogarRepositoryORM
from asistente.infrastructure.database.repositories.propuesta_command_repository_orm import (
    PropuestaCommandRepositoryORM,
)
from asistente.infrastructure.database.repositories.recuerdo_command_repository_orm import RecuerdoCommandRepositoryORM
from asistente.infrastructure.database.repositories.recuerdo_query_service_orm import RecuerdoQueryServiceORM
from asistente.infrastructure.database.repositories.valoracion_command_repository_orm import (
    ValoracionCommandRepositoryORM,
)
from asistente.infrastructure.database.repositories.valoracion_query_service_orm import ValoracionQueryServiceORM
from asistente.infrastructure.documentos.extractor_de_texto import ExtractorDeTexto
from asistente.infrastructure.embeddings.embeddings_fastembed import EmbeddingsFastembed
from asistente.infrastructure.estado.estado_desde_ajustes_y_circuitos import EstadoDesdeAjustesYCircuitos
from asistente.infrastructure.externos.eurostat_indice_de_precios import IndiceDePreciosEurostat
from asistente.infrastructure.externos.frankfurter_tipo_de_cambio import TipoDeCambioFrankfurter
from asistente.infrastructure.externos.nager_festivos import FestivosNager
from asistente.infrastructure.finanzas.consultas_en_finanzas import ConsultasEnFinanzas
from asistente.infrastructure.finanzas.ejecutor_de_propuestas_en_finanzas import EjecutorDePropuestasEnFinanzas
from asistente.infrastructure.finanzas.exportador_en_finanzas import ExportadorEnFinanzas
from asistente.infrastructure.hogares.membresias_en_hogares import MembresiasEnHogares
from asistente.infrastructure.llm.anthropic_llm import AnthropicLLM
from asistente.infrastructure.llm.cliente_anthropic import cliente_anthropic
from asistente.infrastructure.llm.cliente_openai import cliente_del_proceso
from asistente.infrastructure.llm.detector_con_politica import DetectorConPolitica
from asistente.infrastructure.llm.detector_prompt_guard import DetectorPromptGuard
from asistente.infrastructure.llm.llm_con_reserva import LLMConReserva
from asistente.infrastructure.llm.llm_sin_conexion import LLMSinConexion
from asistente.infrastructure.llm.openai_compatible_llm import OpenAICompatibleLLM
from asistente.infrastructure.mcp.pool import PoolMCP
from asistente.infrastructure.mcp.servidor_mcp_remoto import ServidorMCPRemoto
from asistente.infrastructure.messaging.programador_de_analisis_celery import ProgramadorDeAnalisisCelery
from asistente.infrastructure.messaging.programador_de_compactacion_celery import ProgramadorDeCompactacionCelery
from asistente.infrastructure.messaging.programador_de_indexado_celery import ProgramadorDeIndexadoCelery
from asistente.infrastructure.notificaciones.avisos_de_progreso_ws import AvisosDeProgresoWS
from asistente.infrastructure.sql.consultas_sql_postgres import ConsultasSQLPostgres
from asistente.infrastructure.storage.almacen_django import AlmacenDjango
from asistente.infrastructure.tarifas.tarifas_desde_ajustes import TarifasDesdeAjustes
from asistente.infrastructure.telemetria import instrumentos
from asistente.infrastructure.telemetria.llm_medido import LLMMedido
from asistente.infrastructure.telemetria.telemetria_otel import TelemetriaOTel
from asistente.infrastructure.tickets.lector_de_adjuntos_en_tickets import LectorDeAdjuntosEnTickets
from asistente.infrastructure.tickets.tickets_en_tickets import TicketsEnTickets
from core.application.ports.i_reloj import IReloj
from core.infrastructure.cache.circuit_breaker import CircuitBreaker
from core.infrastructure.clock.reloj_django import RelojDjango
from core.infrastructure.database.unidad_de_trabajo_django import UnidadDeTrabajoDjango


def llm(modelo: str | None = None) -> ILLM:
    """El principal con su reserva (módulo 94); con `modelo`, solo ese (probar_llm --modelo)."""
    for m in [modelo] if modelo else [settings.ASISTENTE_MODELO, *settings.ASISTENTE_MODELOS_RESERVA]:
        if not _clave(m):  # mejor esto, al montar el LLM, que un 401 en mitad de una conversación
            ajuste = "ANTHROPIC_API_KEY" if _proveedor(m) == "anthropic" else "GROQ_API_KEY"
            raise ImproperlyConfigured(f"Falta {ajuste}: el asistente no puede hablar con {m}.")
    if modelo:
        return LLMSinConexion(_medido(modelo))
    modelos = [settings.ASISTENTE_MODELO, *settings.ASISTENTE_MODELOS_RESERVA]
    # LLMSinConexion por fuera: la conexión se suelta una vez por llamada, antes de la reserva y sus reintentos
    return LLMSinConexion(LLMConReserva([(_medido(m), _circuito(m)) for m in modelos]))


def llm_auxiliar() -> ILLM:
    """Módulo 97: el modelo pequeño, para las tareas fáciles (el título de una conversación). Con su reserva: el
    principal (en Groq, cada modelo tiene su cuota: si el pequeño la agota, el grande suele tenerla)."""
    modelos = [settings.ASISTENTE_MODELO_AUXILIAR, settings.ASISTENTE_MODELO]
    for m in modelos:  # con Claude de principal, el auxiliar sigue siendo de Groq si no se cambia: necesita su clave
        if ajuste := _falta(m):
            raise ImproperlyConfigured(
                f"Falta {ajuste}: el asistente no puede hablar con {m} (ASISTENTE_MODELO_AUXILIAR)."
            )
    return LLMSinConexion(LLMConReserva([(_medido(m), _circuito(m)) for m in modelos]))


def _medido(modelo: str) -> ILLM:
    """Módulo 98: cada modelo, medido (span y métricas GenAI de OpenTelemetry). Sin OTEL_ENABLED no cuesta nada: la API
    de OpenTelemetry sin SDK no hace nada.

    Módulo 106: el adapter, por el nombre del modelo. Los de Anthropic empiezan por "claude-"; el resto, Chat
    Completions (Groq u otro compatible). Así se mezclan en la misma cadena de reserva: Claude de principal y Groq de
    reserva, o al revés, sin un ajuste de "proveedor" que se pueda olvidar."""
    if _proveedor(modelo) == "anthropic":
        return LLMMedido(
            AnthropicLLM(
                cliente=cliente_anthropic(settings.ANTHROPIC_API_KEY, settings.ASISTENTE_TIMEOUT), modelo=modelo
            ),
            proveedor="anthropic",
            base_url="https://api.anthropic.com",
            precio=precio,
        )
    cliente = cliente_del_proceso(settings.ASISTENTE_BASE_URL, settings.GROQ_API_KEY, settings.ASISTENTE_TIMEOUT)
    return LLMMedido(
        OpenAICompatibleLLM(cliente=cliente, modelo=modelo),
        proveedor=settings.ASISTENTE_PROVEEDOR,
        base_url=settings.ASISTENTE_BASE_URL,
        precio=precio,
    )


def _proveedor(modelo: str) -> str:
    return "anthropic" if modelo.startswith("claude-") else settings.ASISTENTE_PROVEEDOR


def _clave(modelo: str) -> str:
    return settings.ANTHROPIC_API_KEY if _proveedor(modelo) == "anthropic" else settings.GROQ_API_KEY


def _falta(modelo: str) -> str:
    """Módulo 107: el ajuste que le falta a ese modelo para poder llamarlo, o "" si tiene su clave (para el estado: el
    503 de "falta configuración" antes de empezar, y el detalle en el log)."""
    if _clave(modelo):
        return ""
    return "ANTHROPIC_API_KEY" if _proveedor(modelo) == "anthropic" else "GROQ_API_KEY"


def _circuito(modelo: str) -> CircuitBreaker:
    """Tres fallos transitorios seguidos (tras los reintentos del adapter) y ese modelo descansa 2 minutos. El estado
    vive en Redis: lo comparten todos los procesos, como el de la IA de los tickets."""
    return CircuitBreaker(f"llm:{modelo}", umbral=3, enfriamiento=120)


def precio(modelo: str) -> Precio | None:
    """None si el modelo no está en la tabla: mejor "coste desconocido" que un coste inventado."""
    return TarifasDesdeAjustes().precio(modelo)


def tools(chat: bool = False) -> list[Tool]:
    """El catálogo (módulo 95). El orden es el de la declaración: las más usadas, primero.

    Con `chat` (módulo 97), además las del canal del chat: las que producen algo que solo una interfaz puede enseñar
    (un gráfico, un archivo para descargar, una propuesta con su botón de confirmar). En la terminal no tendrían sentido.
    """
    finanzas = ConsultasEnFinanzas()
    consulta = _de_consulta(finanzas)
    if not chat:
        return consulta
    return [
        *consulta,
        GraficoTool(calculadora=CalculadoraDeGraficos(consulta)),
        ExportarTool(finanzas=finanzas, exportador=ExportadorEnFinanzas(almacen=AlmacenDjango())),
        ProponerMovimientoTool(finanzas=finanzas),
        RecordarTool(recuerdos=RecuerdoCommandRepositoryORM(), reloj=RelojDjango()),  # módulo 99
        OlvidarTool(recuerdos=RecuerdoCommandRepositoryORM(), consultas=RecuerdoQueryServiceORM()),  # su ejercicio 1
        BuscarAyudaTool(buscador=buscador_de_ayuda()),  # módulo 100
        BuscarEnDocumentosTool(buscador=buscador_de_documentos()),  # módulo 100b
        BuscarEnConversacionesTool(consultas=ConversacionQueryServiceORM()),  # módulo 105: la memoria
        *_text_to_sql(),  # módulo 101: solo si se enciende (ASISTENTE_TEXT_TO_SQL) y el rol tiene contraseña
        *_remotas(),  # módulo 104: las tools aprobadas de otros servidores MCP
    ]


def _de_consulta(finanzas: ConsultasEnFinanzas) -> list[Tool]:
    return [
        ResumenMesTool(finanzas=finanzas),
        GastoPorCategoriaTool(finanzas=finanzas),
        CompararMesesTool(finanzas=finanzas),  # ejercicio 2 del 95
        BuscarMovimientosTool(finanzas=finanzas),
        TendenciaTool(finanzas=finanzas),
        TopComerciosTool(finanzas=finanzas),
        EstadoPresupuestosTool(finanzas=finanzas),
        PrevisionFinDeMesTool(finanzas=finanzas),
        ListarCategoriasTool(finanzas=finanzas),
        DetalleTicketTool(tickets=TicketsEnTickets()),
        TipoDeCambioTool(divisas=_tipo_de_cambio(settings.ASISTENTE_FRANKFURTER_URL)),
        CompararConIpcTool(finanzas=finanzas, precios=_indice_de_precios(settings.ASISTENTE_EUROSTAT_URL)),
        DiasFestivosTool(festivos=_festivos(settings.ASISTENTE_NAGER_URL)),  # ejercicio 1 del 95
        ListarCuentasTool(finanzas=finanzas),  # módulo 97
        ListarMiembrosTool(membresias=MembresiasEnHogares()),
    ]


# Los adapters de servicios externos guardan su cliente HTTP (conexión abierta, TLS ya negociado): uno por proceso
@functools.lru_cache(maxsize=2)
def _tipo_de_cambio(base_url: str) -> TipoDeCambioFrankfurter:
    return TipoDeCambioFrankfurter(base_url=base_url)


@functools.lru_cache(maxsize=2)
def _indice_de_precios(base_url: str) -> IndiceDePreciosEurostat:
    return IndiceDePreciosEurostat(base_url=base_url)


@functools.lru_cache(maxsize=2)
def _festivos(base_url: str) -> FestivosNager:
    return FestivosNager(base_url=base_url)


def agente(observador: IObservadorAgente | None = None, modelo: str | None = None, chat: bool = False) -> Agente:
    limites = Limites(
        segundos=settings.ASISTENTE_SEGUNDOS_POR_PREGUNTA,
        max_tokens_por_pregunta=settings.ASISTENTE_TOKENS_POR_PREGUNTA,
        max_tokens_por_vuelta=settings.ASISTENTE_TOKENS_POR_VUELTA,
    )
    return Agente(
        llm=llm(modelo),
        tools=tools(chat),
        limites=limites,
        observador=observador,
        telemetria=TelemetriaOTel(),
        vigilante=vigilante(),  # módulo 102
    )


def contexto(usuario_id: int, hogar_id: int, reloj: IReloj | None = None) -> ContextoPregunta:
    """`reloj`: otro momento (ejercicio 2 del 96: ver el prompt de otro día). Por defecto, el de Django."""
    return ContextoPregunta.abrir(
        usuario_id=usuario_id, hogar_id=hogar_id, membresias=MembresiasEnHogares(), reloj=reloj or RelojDjango()
    )


# ── Módulo 97: el chat ──
def _calculadora() -> CalculadoraDeGraficos:
    return CalculadoraDeGraficos(_de_consulta(ConsultasEnFinanzas()))


def responder_pregunta() -> IResponderPreguntaUseCase:
    return ResponderPreguntaUseCase(
        conversaciones=ConversacionCommandRepositoryORM(),
        propuestas=PropuestaCommandRepositoryORM(),
        crear_agente=lambda observador: agente(observador, chat=True),
        llm_auxiliar=llm_auxiliar(),
        membresias=MembresiasEnHogares(),
        lector=LectorDeAdjuntosEnTickets(),
        almacen=AlmacenDjango(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
        planes=PlanDelHogarRepositoryORM(),
        tarifas=TarifasDesdeAjustes(),
        consumos=ConsumoRepositoryORM(),
        consultas_de_consumo=ConsumoQueryServiceORM(),
        recuerdos=RecuerdoQueryServiceORM(),
        compactacion=ProgramadorDeCompactacionCelery(),
        vigilante=vigilante(),  # módulo 102: el texto de los adjuntos
    )


def crear_conversacion() -> ICrearConversacionUseCase:
    return CrearConversacionUseCase(
        conversaciones=ConversacionCommandRepositoryORM(),
        carpetas=CarpetaCommandRepositoryORM(),
        uow=UnidadDeTrabajoDjango(),
    )


def modificar_conversacion() -> IModificarConversacionUseCase:
    return ModificarConversacionUseCase(
        conversaciones=ConversacionCommandRepositoryORM(),
        carpetas=CarpetaCommandRepositoryORM(),
        uow=UnidadDeTrabajoDjango(),
    )


def eliminar_conversacion() -> IEliminarConversacionUseCase:
    return EliminarConversacionUseCase(
        conversaciones=ConversacionCommandRepositoryORM(), almacen=AlmacenDjango(), uow=UnidadDeTrabajoDjango()
    )


def listar_conversaciones() -> IListarConversacionesUseCase:
    return ListarConversacionesUseCase(consultas=ConversacionQueryServiceORM())


def obtener_conversacion() -> IObtenerConversacionUseCase:
    return ObtenerConversacionUseCase(consultas=ConversacionQueryServiceORM(), almacen=AlmacenDjango())


def crear_carpeta() -> ICrearCarpetaUseCase:
    return CrearCarpetaUseCase(carpetas=CarpetaCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


def modificar_carpeta() -> IModificarCarpetaUseCase:  # ejercicio 1 del 97
    return ModificarCarpetaUseCase(carpetas=CarpetaCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


def eliminar_carpeta() -> IEliminarCarpetaUseCase:
    return EliminarCarpetaUseCase(carpetas=CarpetaCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


def listar_carpetas() -> IListarCarpetasUseCase:
    return ListarCarpetasUseCase(consultas=ConversacionQueryServiceORM())


def confirmar_propuesta() -> IConfirmarPropuestaUseCase:
    return ConfirmarPropuestaUseCase(
        propuestas=PropuestaCommandRepositoryORM(),
        ejecutor=EjecutorDePropuestasEnFinanzas(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
    )


def descartar_propuesta() -> IDescartarPropuestaUseCase:
    return DescartarPropuestaUseCase(propuestas=PropuestaCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


def fijar_grafico() -> IFijarGraficoUseCase:
    return FijarGraficoUseCase(
        graficos=GraficoFijadoCommandRepositoryORM(),
        calculadora=_calculadora(),
        membresias=MembresiasEnHogares(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
    )


def listar_graficos_fijados() -> IListarGraficosFijadosUseCase:
    return ListarGraficosFijadosUseCase(
        consultas=GraficoFijadoQueryServiceORM(),
        calculadora=_calculadora(),
        membresias=MembresiasEnHogares(),
        reloj=RelojDjango(),
    )


def quitar_grafico() -> IQuitarGraficoUseCase:
    return QuitarGraficoUseCase(graficos=GraficoFijadoCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


# ── Módulo 98: cuotas y costes ──
def consultar_cuota() -> IConsultarCuotaUseCase:
    return ConsultarCuotaUseCase(
        membresias=MembresiasEnHogares(),
        planes=PlanDelHogarRepositoryORM(),
        tarifas=TarifasDesdeAjustes(),
        consumos=ConsumoQueryServiceORM(),
        reloj=RelojDjango(),
    )


def informe_de_costes() -> IInformeDeCostesUseCase:
    return InformeDeCostesUseCase(consumos=ConsumoQueryServiceORM())


def asignar_plan() -> IAsignarPlanUseCase:
    return AsignarPlanUseCase(planes=PlanDelHogarRepositoryORM(), uow=UnidadDeTrabajoDjango())


def contar_hogares_sin_cuota() -> IContarHogaresSinCuotaUseCase:  # ejercicio 2 del 98
    return ContarHogaresSinCuotaUseCase(
        consumos=ConsumoQueryServiceORM(),
        planes=PlanDelHogarRepositoryORM(),
        tarifas=TarifasDesdeAjustes(),
        reloj=RelojDjango(),
    )


# ── Módulo 99: el contexto largo ──
def compactar_conversacion() -> ICompactarConversacionUseCase:
    return CompactarConversacionUseCase(
        conversaciones=ConversacionCommandRepositoryORM(),
        llm=llm_auxiliar(),
        consumos=ConsumoRepositoryORM(),
        tarifas=TarifasDesdeAjustes(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
        umbral=settings.ASISTENTE_TOKENS_PARA_RESUMIR,
    )


def listar_recuerdos() -> IListarRecuerdosUseCase:
    return ListarRecuerdosUseCase(consultas=RecuerdoQueryServiceORM())


def olvidar_recuerdo() -> IOlvidarRecuerdoUseCase:
    return OlvidarRecuerdoUseCase(recuerdos=RecuerdoCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


def ver_contexto() -> IVerContextoUseCase:  # ejercicio 2 del 99
    return VerContextoUseCase(
        conversaciones=ConversacionCommandRepositoryORM(), recuerdos=RecuerdoQueryServiceORM(), limites=Limites()
    )


# ── Módulo 100: la ayuda (RAG) ──
def embeddings(descargar: bool = False) -> IEmbeddings | None:
    """None si no hay modelo configurado (los tests, el E2E): la búsqueda va solo por texto. Solo los comandos
    descargan el modelo (`descargar`); el chat usa el que haya en la caché, o busca por texto."""
    if not settings.ASISTENTE_EMBEDDINGS:
        return None
    return EmbeddingsFastembed(
        modelo=settings.ASISTENTE_EMBEDDINGS, cache=settings.ASISTENTE_EMBEDDINGS_CACHE, descargar=descargar
    )


def buscador_de_ayuda(llm: ILLM | None = None) -> BuscadorDeAyuda:
    return BuscadorDeAyuda(indice=IndiceDeAyudaPG(), embeddings=embeddings(), llm=llm or llm_auxiliar())


def indexar_ayuda() -> IIndexarAyudaUseCase:
    return IndexarAyudaUseCase(
        fuente=FuenteDeAyudaEnDisco(),
        indice=IndiceDeAyudaPG(),
        embeddings=embeddings(descargar=True),  # el comando del despliegue: puede (y debe) traer el modelo
        uow=UnidadDeTrabajoDjango(),
        vigilante=vigilante(),  # ejercicio 2 del 102
    )


# ── Módulo 101: text-to-SQL ──
def _text_to_sql() -> list[Tool]:
    consultas = ConsultasSQLPostgres()
    return [ConsultarSQLTool(consultas=consultas)] if settings.ASISTENTE_TEXT_TO_SQL and consultas.disponible() else []


def agente_sql() -> Agente:
    """El de la comparación (manage.py comparar_sql_y_tools): el mismo bucle y el mismo prompt, con UNA tool."""
    limites = Limites(
        segundos=settings.ASISTENTE_SEGUNDOS_POR_PREGUNTA,
        max_tokens_por_pregunta=settings.ASISTENTE_TOKENS_POR_PREGUNTA,
    )
    return Agente(
        llm=llm(),
        tools=[ConsultarSQLTool(consultas=ConsultasSQLPostgres())],
        limites=limites,
        telemetria=TelemetriaOTel(),
        vigilante=vigilante(),
    )


def agente_ambos() -> Agente:
    """Lo que se despliega con ASISTENTE_TEXT_TO_SQL: las tools del chat Y consultar_sql. En la comparación, para ver
    cuál elige el modelo cuando las dos sirven, y cuánto cuesta llevar todas las declaraciones."""
    limites = Limites(
        segundos=settings.ASISTENTE_SEGUNDOS_POR_PREGUNTA,
        max_tokens_por_pregunta=settings.ASISTENTE_TOKENS_POR_PREGUNTA,
    )
    catalogo = [t for t in tools(chat=True) if t.nombre != "consultar_sql"]  # encendida o no: al final, como en el chat
    return Agente(
        llm=llm(),
        tools=[*catalogo, ConsultarSQLTool(consultas=ConsultasSQLPostgres())],
        limites=limites,
        telemetria=TelemetriaOTel(),
        vigilante=vigilante(),
    )


# ── Módulo 102: la seguridad ──
def vigilante() -> Vigilante | None:
    """El clasificador de inyecciones (Llama Prompt Guard 2 en Groq), con el mismo cliente que el asistente. None si
    no se configura: el resto de las defensas no dependen de él."""
    if not settings.ASISTENTE_DETECTOR_INYECCION:
        return None
    if not settings.GROQ_API_KEY:  # también con Claude de principal: el clasificador es de Groq
        raise ImproperlyConfigured(
            "Falta GROQ_API_KEY para el clasificador de inyecciones (ASISTENTE_DETECTOR_INYECCION). "
            "Sin él, vacía ASISTENTE_DETECTOR_INYECCION: es una decisión, no un descuido."
        )
    cliente = cliente_del_proceso(settings.ASISTENTE_BASE_URL, settings.GROQ_API_KEY, settings.ASISTENTE_TIMEOUT)
    detector = DetectorPromptGuard(cliente=cliente, modelo=settings.ASISTENTE_DETECTOR_INYECCION)
    return Vigilante(
        detector,
        umbral=settings.ASISTENTE_UMBRAL_INYECCION,
        al_detectar=_contar_inyeccion,
        al_no_revisar=_contar_no_revisado,
    )


def _contar_inyeccion(origen: str, puntuacion: float) -> None:
    """Ejercicio 1 del 102: la métrica. Por origen (pocos valores: las tools, "adjunto", "pregunta"), sin hogares."""
    instrumentos.inyecciones.add(1, {"origen": origen})


def _contar_no_revisado(origen: str, resultado: str) -> None:
    """Módulo 102: lo que pasa sin revisar (o se retira sin saber si era una inyección), por origen y resultado."""
    instrumentos.sin_revisar.add(1, {"origen": origen, "resultado": resultado})


def detector_con_politica() -> DetectorConPolitica:
    """Ejercicio 3 del 102: gpt-oss-safeguard-20b con nuestra política (manage.py probar_detector --con-politica)."""
    cliente = cliente_del_proceso(settings.ASISTENTE_BASE_URL, settings.GROQ_API_KEY, settings.ASISTENTE_TIMEOUT)
    return DetectorConPolitica(cliente=cliente)


# ── Módulo 103: las evals ──
def agente_para_evals(modelo: str | None = None) -> Callable[[], Agente]:
    """Un agente nuevo por caso, con las tools del chat y UN modelo: sin reserva (en una eval, el modelo que contesta
    tiene que ser el que se evalúa) y sin clasificador (se evalúa al modelo, no a las barreras: eso es el red team)."""
    llm_evaluado = llm(modelo or settings.ASISTENTE_MODELO)
    return lambda: Agente(llm=llm_evaluado, tools=tools(chat=True), telemetria=TelemetriaOTel())


# ── Módulo 103: las valoraciones (la señal de producción) ──
def valorar_respuesta() -> IValorarRespuestaUseCase:
    return ValorarRespuestaUseCase(
        valoraciones=ValoracionCommandRepositoryORM(),
        consultas=ValoracionQueryServiceORM(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
    )


def quitar_valoracion() -> IQuitarValoracionUseCase:
    return QuitarValoracionUseCase(
        valoraciones=ValoracionCommandRepositoryORM(),
        consultas=ValoracionQueryServiceORM(),
        uow=UnidadDeTrabajoDjango(),
    )


def informe_de_valoraciones() -> IInformeDeValoracionesUseCase:
    return InformeDeValoracionesUseCase(consultas=ValoracionQueryServiceORM(), reloj=RelojDjango())


def revisar_valoracion() -> IRevisarValoracionUseCase:
    return RevisarValoracionUseCase(valoraciones=ValoracionCommandRepositoryORM(), uow=UnidadDeTrabajoDjango())


# ── Módulo 104: MCP ──
logger = logging.getLogger(__name__)


def hogares_de(usuario_id: int) -> list[dict]:
    """Para listar_hogares del servidor MCP: los hogares de la persona, con su rol."""
    return [
        {"id": h.id, "nombre": h.nombre, "moneda": h.moneda, "rol": h.rol}
        for h in MembresiasEnHogares().hogares_de(usuario_id)
    ]


@functools.lru_cache(maxsize=1)
def pool_mcp() -> PoolMCP:
    """Uno por proceso: su bucle de asyncio y un cliente abierto por servidor."""
    return PoolMCP()


def servidores_mcp() -> list[ServidorMCPRemoto]:
    return [
        ServidorMCPRemoto(
            nombre=s["nombre"], url=s["url"], token=s["token"], aprobadas=s.get("aprobadas", {}), pool=pool_mcp()
        )
        for s in settings.ASISTENTE_MCP_SERVIDORES
    ]


def contar_llamada_mcp(cliente: str, tool: str, resultado: str) -> None:
    """Ejercicio 3 del 104: qué aplicaciones usan el servidor MCP, qué tools y cómo acaban. Etiquetas acotadas: los
    clientes registrados, las tools del catálogo y tres resultados (ok, error, limite)."""
    instrumentos.llamadas_mcp.add(1, {"cliente": cliente, "tool": tool, "resultado": resultado})


def _remotas() -> list[Tool]:
    """Las tools de los servidores configurados. Si uno no responde, el chat sigue sin las suyas (y queda en el log).

    Con presupuesto: cada declaración viaja en CADA llamada al modelo (módulo 95) y en el prefijo que se cachea (99).
    Las de fuera, juntas, no pasan de ASISTENTE_MCP_TOKENS_REMOTAS; las que no caben se quedan fuera, avisando. Aprobar
    una tool (huellas_mcp) es decidir que vale lo que cuesta en todas las preguntas."""
    remotas: list[Tool] = []
    gastados = 0
    for servidor in servidores_mcp():
        try:
            declaraciones = servidor.tools()
        except ServicioExternoNoDisponibleException:
            logger.warning("Servidor MCP %s no disponible: el chat, sin sus tools", servidor.nombre)
            continue
        for d in declaraciones:
            coste = estimar_tokens_de_tool(d)
            if gastados + coste > settings.ASISTENTE_MCP_TOKENS_REMOTAS:
                logger.warning("MCP %s: %s no cabe en el presupuesto de tools remotas (~%s tokens): fuera",
                               servidor.nombre, d.nombre, coste)  # fmt: skip
                continue
            gastados += coste
            remotas.append(ToolRemota(servidor=servidor, declaracion=d))
    return remotas


# ── Módulo 105: el orquestador, sus especialistas y el análisis del mes ──
def _especialista(subagente: Subagente, observador: IObservadorAgente | None) -> Agente:
    """Un Agente completo con SU prompt y SOLO sus tools (del catálogo de consulta)."""
    catalogo = {t.nombre: t for t in tools()}
    return Agente(
        llm=llm(),
        tools=[catalogo[n] for n in subagente.tools],
        limites=Limites(max_iteraciones=subagente.max_iteraciones, segundos=60),
        observador=observador,
        telemetria=TelemetriaOTel(),
        vigilante=vigilante(),
        sistema=instrucciones_de(subagente.instrucciones),
        propagar=(SoftTimeLimitExceeded,),  # el soft time limit de la tarea: que pare el análisis, no una tool
    )


def orquestador(observador: IObservadorAgente | None = None) -> Agente:
    """Sin tools de datos: solo sus especialistas (SubagenteTool). El observador lo comparten todos: el contador de
    uso suma lo que gastan, y el progreso ve qué especialista empieza y termina."""
    especialistas = [
        SubagenteTool(subagente=s, crear_agente=lambda s: _especialista(s, observador)) for s in ESPECIALISTAS
    ]
    return Agente(
        llm=llm(),
        tools=especialistas,
        limites=Limites(max_iteraciones=4, segundos=180),
        observador=observador,
        telemetria=TelemetriaOTel(),
        sistema=instrucciones_de(ORQUESTADOR),
        propagar=(SoftTimeLimitExceeded,),
    )


def avisos_de_progreso() -> AvisosDeProgresoWS:
    return AvisosDeProgresoWS()


def pedir_analisis() -> IPedirAnalisisUseCase:
    return PedirAnalisisUseCase(
        membresias=MembresiasEnHogares(),
        programador=ProgramadorDeAnalisisCelery(),
        planes=PlanDelHogarRepositoryORM(),
        tarifas=TarifasDesdeAjustes(),
        consumos=ConsumoQueryServiceORM(),
        reloj=RelojDjango(),
        control=ControlDeAnalisisEnCache(),  # ejercicio 3
        estado=estado_del_asistente(),  # módulo 107
    )


def cancelar_analisis() -> ICancelarAnalisisUseCase:  # ejercicio 1
    return CancelarAnalisisUseCase(control=ControlDeAnalisisEnCache())


def analizar_mes() -> IAnalizarMesUseCase:
    return AnalizarMesUseCase(
        crear_orquestador=orquestador,
        conversaciones=ConversacionCommandRepositoryORM(),
        membresias=MembresiasEnHogares(),
        avisos=avisos_de_progreso(),
        consumos=ConsumoRepositoryORM(),
        tarifas=TarifasDesdeAjustes(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
        control=ControlDeAnalisisEnCache(),  # ejercicios 1 y 3
        max_tokens=settings.ASISTENTE_ANALISIS_MAX_TOKENS,  # ejercicio 2
        estado=estado_del_asistente(),  # 107, ejercicio 1: lo encolado antes de apagarlo tampoco se ejecuta
    )


# ── Módulo 107: producción ──
def estado_del_asistente() -> IEstadoDelAsistente:
    return EstadoDesdeAjustesYCircuitos(circuito=_circuito, falta=_falta, apagado=apagado_en_vigor)


def obtener_estado() -> IObtenerEstadoUseCase:
    return ObtenerEstadoUseCase(estado=estado_del_asistente())


def purgar_conversaciones() -> PurgarConversacionesUseCase:
    return PurgarConversacionesUseCase(
        conversaciones=ConversacionCommandRepositoryORM(),
        almacen=AlmacenDjango(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
        dias=settings.ASISTENTE_RETENCION_DIAS,
    )


def barrer_archivos() -> BarrerArchivosUseCase:
    return BarrerArchivosUseCase(almacen=AlmacenDjango(), en_uso=ArchivosEnUsoORM(), reloj=RelojDjango())


def exportar_mis_datos() -> ExportarMisDatosUseCase:  # ejercicio 2
    return ExportarMisDatosUseCase(
        conversaciones=ConversacionQueryServiceORM(),
        recuerdos=RecuerdoQueryServiceORM(),
        valoraciones=ValoracionQueryServiceORM(),
    )


# ── Módulo 100b: los documentos del hogar (RAG con permisos) ──
def buscador_de_documentos() -> BuscadorDeDocumentos:
    return BuscadorDeDocumentos(indice=IndiceDeDocumentosPG(), embeddings=embeddings())


def subir_documento() -> ISubirDocumentoUseCase:
    return SubirDocumentoUseCase(
        documentos=DocumentoCommandRepositoryORM(),
        almacen=AlmacenDjango(),
        programador=ProgramadorDeIndexadoCelery(),
        reloj=RelojDjango(),
        uow=UnidadDeTrabajoDjango(),
        max_documentos=settings.ASISTENTE_MAX_DOCUMENTOS,  # ejercicio 2
    )


def indexar_documento() -> IIndexarDocumentoUseCase:
    return IndexarDocumentoUseCase(
        documentos=DocumentoCommandRepositoryORM(),
        almacen=AlmacenDjango(),
        extractor=ExtractorDeTexto(),
        indice=IndiceDeDocumentosPG(),
        embeddings=embeddings(descargar=True),  # en el worker: puede traer el modelo la primera vez
        uow=UnidadDeTrabajoDjango(),
    )


def borrar_privados_de_quien_se_va() -> IBorrarPrivadosDeQuienSeVaUseCase:  # revisión del 100b
    return BorrarPrivadosDeQuienSeVaUseCase(
        documentos=DocumentoCommandRepositoryORM(),
        indice=IndiceDeDocumentosPG(),
        almacen=AlmacenDjango(),
        membresias=MembresiasEnHogares(),
        uow=UnidadDeTrabajoDjango(),
    )


def cambiar_documento() -> ICambiarDocumentoUseCase:
    return CambiarDocumentoUseCase(
        documentos=DocumentoCommandRepositoryORM(),
        indice=IndiceDeDocumentosPG(),
        programador=ProgramadorDeIndexadoCelery(),
        uow=UnidadDeTrabajoDjango(),
    )


def borrar_documento() -> IBorrarDocumentoUseCase:
    return BorrarDocumentoUseCase(
        documentos=DocumentoCommandRepositoryORM(),
        indice=IndiceDeDocumentosPG(),
        almacen=AlmacenDjango(),
        uow=UnidadDeTrabajoDjango(),
    )


def listar_documentos() -> IListarDocumentosUseCase:
    return ListarDocumentosUseCase(consultas=DocumentoQueryServiceORM())


def obtener_documento() -> IObtenerDocumentoUseCase:
    return ObtenerDocumentoUseCase(documentos=DocumentoCommandRepositoryORM(), almacen=AlmacenDjango())


def documentos_a_reindexar() -> list[tuple[int, int]]:
    return DocumentoCommandRepositoryORM().todos()


def programador_de_indexado() -> ProgramadorDeIndexadoCelery:  # ejercicio 3
    return ProgramadorDeIndexadoCelery()
