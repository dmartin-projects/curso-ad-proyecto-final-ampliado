import type { components } from '../../../core/api/esquema';
import { GraficoDeDatos } from '../../../shared/interfaces/grafico-de-datos';

type S = components['schemas'];

export type Conversacion = S['Conversacion'];
export type ConversacionDetalle = S['ConversacionDetalle'];
export type Carpeta = S['Carpeta'];
export type Propuesta = S['Propuesta'];
export type Cuota = S['Cuota'];
export type Recuerdo = S['Recuerdo'];
export type DocumentoDelHogar = S['Documento']; // módulo 100b
export type VisibilidadDeDocumento = S['VisibilidadDeDocumentoEnum'];
export type ValorDeValoracion = S['ValorDeValoracionEnum']; // módulo 103: 'bien' (👍) | 'mal' (👎)
export type Valoracion = S['Valoracion'];
export type AnalisisPedido = S['AnalisisPedido'];
export type EstadoDelAsistente = S['EstadoDelAsistente'];

/** Un gráfico del chat: los datos y QUÉ los produce (la especificación, para fijarlo en el dashboard). */
export interface GraficoDelChat extends GraficoDeDatos {
  fuente: string;
  argumentos: Record<string, unknown>;
}

export interface ArchivoDelChat {
  nombre: string;
  filas: number;
  url?: string; // firmada: caduca. Al abrir la conversación, la API da una nueva
}

/** Módulo 99: lo que la persona pidió recordar, en el momento en que el asistente lo guarda. */
export interface RecuerdoDelChat {
  id: number;
  texto: string;
}

/** Una fuente citada en la respuesta. Módulo 100b: un trozo de un documento del hogar, con su documento y su página
 * (`fuente` es entonces la cita, «D12·p3»). Se llama así porque el ejercicio 2 del 100 la usa para la ayuda. */
export interface FuenteDeAyuda {
  fuente: string; // la cita D12·p3 (o, en la ayuda, documento#sección)
  titulo: string; // el nombre del documento
  documento?: number; // solo las de documentos del hogar (módulo 100b)
  pagina?: number;
  fragmento?: string; // lo que dice ese trozo: de dónde sale el dato
}

/** Módulo 101: una consulta SQL del asistente y lo que devolvió («Ver los datos»). */
export interface ConsultaDelChat {
  sql: string;
  columnas: string[];
  filas: unknown[][];
  recortado: boolean;
}

/** Módulo 97: una cifra de la respuesta, para pintarla como tarjeta (el backend ya comprobó que está en el texto). */
export interface CifraDelChat {
  concepto: string; // «Gasto de septiembre»
  importe: string; // tal como lo dice la respuesta: «776,59 €»
}

export interface PropuestaDelChat {
  id: number;
  tipo: string;
  resumen: string;
  estado: 'pendiente' | 'confirmada' | 'descartada';
}

/** Lo que acompaña a una respuesta: lo que la interfaz pinta, no lo que lee el modelo. */
export interface DatosDelMensaje {
  graficos?: GraficoDelChat[];
  archivos?: ArchivoDelChat[];
  propuestas?: PropuestaDelChat[];
  recuerdos?: RecuerdoDelChat[];
  fuentes?: FuenteDeAyuda[];
  citas_inventadas?: string[]; // módulo 100b: citas [D9·p4] que no salieron de la búsqueda
  consultas?: ConsultaDelChat[];
  avisos?: string[]; // módulo 102: lo que se ha descartado por seguridad
  cifras?: CifraDelChat[];
  seguimiento?: string[];
}

export interface MensajeChat {
  id?: number;
  rol: 'usuario' | 'modelo';
  texto: string;
  datos: DatosDelMensaje;
  incompleto?: boolean;
  nombreAdjunto?: string;
  valoracion?: ValorDeValoracion | null; // módulo 103: la de quien la mira
}

/** Módulo 103: lo que sale del componente de valorar. `valor` null: quitar la valoración. */
export interface CambioDeValoracion {
  valor: ValorDeValoracion | null;
  comentario: string;
}

/**
 * Los Server-Sent Events de POST …/preguntar/ (asistente/infrastructure/api/v1/views/preguntar_view.py). El nombre
 * del evento va en `evento` y no en `tipo`: los datos de un gráfico o de una propuesta ya traen su propio `tipo`.
 */
export type EventoChat =
  | { evento: 'inicio'; conversacion: number; pregunta: number }
  | { evento: 'tool'; nombre: string; texto: string }
  | { evento: 'texto'; delta: string }
  | ({ evento: 'grafico' } & GraficoDelChat)
  | ({ evento: 'archivo' } & ArchivoDelChat)
  | ({ evento: 'propuesta' } & PropuestaDelChat)
  | ({ evento: 'recuerdo' } & RecuerdoDelChat)
  | { evento: 'fuentes'; fuentes: FuenteDeAyuda[] }
  | ({ evento: 'datos' } & ConsultaDelChat)
  | { evento: 'aviso'; texto: string }
  | { evento: 'titulo'; titulo: string }
  | ({ evento: 'fin'; mensaje: number; texto: string } & DatosDelMensaje)
  | { evento: 'error'; detalle: string };

/** Lo que la persona manda: el texto y, si quiere, una foto o un PDF. */
export interface Pregunta {
  texto: string;
  archivo?: File;
}

/** Módulo 105: un aviso del análisis del mes, por el WebSocket (evento "asistente.analisis"). */
export interface AvisoDeAnalisis {
  tarea: string;
  estado: 'en_curso' | 'terminado' | 'fallido' | 'cancelado'; // cancelado: ejercicio 1
  paso: string;
  conversacion?: number;
}
