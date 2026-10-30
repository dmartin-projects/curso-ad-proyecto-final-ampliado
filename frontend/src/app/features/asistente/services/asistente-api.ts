import { HttpClient, HttpEventType } from '@angular/common/http';
import { inject, Service } from '@angular/core';
import { map, mergeMap, Observable } from 'rxjs';

import { APP_CONFIG } from '../../../core/config';
import { archivoDe } from '../../../core/http/archivos';

import {
  AnalisisPedido,
  Carpeta,
  Conversacion,
  ConversacionDetalle,
  Cuota,
  DocumentoDelHogar,
  EstadoDelAsistente,
  EventoChat,
  GraficoDelChat,
  Pregunta,
  Propuesta,
  Recuerdo,
  Valoracion,
  ValorDeValoracion,
  VisibilidadDeDocumento,
} from '../interfaces/asistente.models';
import { LectorSSE } from './eventos-sse';

@Service()
export class AsistenteApi {
  private readonly http = inject(HttpClient);
  private readonly api = inject(APP_CONFIG).apiUrl;
  private readonly base = (h: number) => `${this.api}/hogares/${h}/asistente`;

  /** Con `q` (ejercicio 2 del 97), las que lo tienen en el título o en algún mensaje. */
  conversaciones(hogarId: number, carpeta?: number | null, q = '') {
    return this.http.get<Conversacion[]>(`${this.base(hogarId)}/conversaciones/`, {
      params: { ...(carpeta ? { carpeta } : {}), ...(q.trim() ? { q: q.trim() } : {}) },
    });
  }

  crear(hogarId: number, carpeta?: number | null) {
    return this.http.post<ConversacionDetalle>(`${this.base(hogarId)}/conversaciones/`, {
      carpeta: carpeta ?? null,
    });
  }

  leer(hogarId: number, id: number) {
    return this.http.get<ConversacionDetalle>(`${this.base(hogarId)}/conversaciones/${id}/`);
  }

  modificar(hogarId: number, id: number, cambios: { titulo?: string; carpeta?: number | null }) {
    return this.http.patch<ConversacionDetalle>(
      `${this.base(hogarId)}/conversaciones/${id}/`,
      cambios,
    );
  }

  /** Ejercicio 3 del 97: por la API (con el JWT), no con un <a href>, que no lleva la cabecera Authorization. */
  markdown(hogarId: number, id: number) {
    return this.http
      .get(`${this.base(hogarId)}/conversaciones/${id}/markdown/`, {
        responseType: 'blob',
        observe: 'response',
      })
      .pipe(map((r) => archivoDe(r, `conversacion-${id}.md`)));
  }

  borrar(hogarId: number, id: number) {
    return this.http.delete<void>(`${this.base(hogarId)}/conversaciones/${id}/`);
  }

  /** Módulo 98: lo gastado hoy (por quien pide) y este mes (por el hogar), con los límites de su plan. */
  cuota(hogarId: number) {
    return this.http.get<Cuota>(`${this.base(hogarId)}/cuota/`);
  }

  /** Módulo 105: encargar el análisis del mes (202: lo hace Celery; el progreso llega por el WebSocket). */
  analizar(hogarId: number, tarea: string, mes?: string) {
    return this.http.post<AnalisisPedido>(`${this.base(hogarId)}/analisis/`, { tarea, mes });
  }

  /** Módulo 107: si el asistente está disponible (apagado, o sin ningún modelo que responda). */
  estado(hogarId: number) {
    return this.http.get<EstadoDelAsistente>(`${this.base(hogarId)}/estado/`);
  }

  /** Ejercicio 1 del 105: pedir que pare (lo verá el worker entre especialista y especialista). */
  cancelarAnalisis(hogarId: number, tarea: string) {
    return this.http.delete<void>(`${this.base(hogarId)}/analisis/${tarea}/`);
  }

  /** Módulo 99: lo que el asistente recuerda de quien pide (lo guarda la tool `recordar`). */
  recuerdos(hogarId: number) {
    return this.http.get<Recuerdo[]>(`${this.base(hogarId)}/recuerdos/`);
  }

  olvidar(hogarId: number, id: number) {
    return this.http.delete<void>(`${this.base(hogarId)}/recuerdos/${id}/`);
  }

  /** Módulo 103: 👍 o 👎 a una respuesta. PUT: repetirlo (un reintento, un doble clic) deja lo mismo. */
  valorar(
    hogarId: number,
    conversacion: number,
    mensaje: number,
    valor: ValorDeValoracion,
    comentario = '',
  ) {
    return this.http.put<Valoracion>(this.valoracion(hogarId, conversacion, mensaje), {
      valor,
      comentario,
    });
  }

  quitarValoracion(hogarId: number, conversacion: number, mensaje: number) {
    return this.http.delete<void>(this.valoracion(hogarId, conversacion, mensaje));
  }

  private valoracion(hogarId: number, conversacion: number, mensaje: number) {
    return `${this.base(hogarId)}/conversaciones/${conversacion}/mensajes/${mensaje}/valoracion/`;
  }

  /** Módulo 100b: los documentos del hogar que quien pide puede ver (los privados de otros, no). */
  documentos(hogarId: number) {
    return this.http.get<DocumentoDelHogar[]>(`${this.base(hogarId)}/documentos/`);
  }

  /** 202 (se indexa en el worker) o 200 si ese archivo ya estaba: el mismo documento. */
  subirDocumento(hogarId: number, archivo: File, visibilidad: VisibilidadDeDocumento) {
    const datos = new FormData();
    datos.append('archivo', archivo);
    datos.append('visibilidad', visibilidad);
    return this.http.post<DocumentoDelHogar>(`${this.base(hogarId)}/documentos/`, datos);
  }

  cambiarDocumento(
    hogarId: number,
    id: number,
    cambios: { nombre?: string; visibilidad?: VisibilidadDeDocumento },
  ) {
    return this.http.patch<DocumentoDelHogar>(`${this.base(hogarId)}/documentos/${id}/`, cambios);
  }

  borrarDocumento(hogarId: number, id: number) {
    return this.http.delete<void>(`${this.base(hogarId)}/documentos/${id}/`);
  }

  /** La URL temporal del archivo: adonde lleva una cita [D12·p3] (un <a href> no lleva el JWT). */
  urlDocumento(hogarId: number, id: number) {
    return this.http
      .get<{ url: string }>(`${this.base(hogarId)}/documentos/${id}/archivo/`)
      .pipe(map((r) => r.url));
  }

  carpetas(hogarId: number) {
    return this.http.get<Carpeta[]>(`${this.base(hogarId)}/carpetas/`);
  }

  crearCarpeta(hogarId: number, nombre: string) {
    return this.http.post<Carpeta>(`${this.base(hogarId)}/carpetas/`, { nombre });
  }

  renombrarCarpeta(hogarId: number, id: number, nombre: string) {
    return this.http.patch<Carpeta>(`${this.base(hogarId)}/carpetas/${id}/`, { nombre });
  }

  borrarCarpeta(hogarId: number, id: number) {
    return this.http.delete<void>(`${this.base(hogarId)}/carpetas/${id}/`);
  }

  confirmar(hogarId: number, propuesta: number) {
    return this.http.post<Propuesta>(
      `${this.base(hogarId)}/propuestas/${propuesta}/confirmar/`,
      null,
    );
  }

  descartar(hogarId: number, propuesta: number) {
    return this.http.post<Propuesta>(
      `${this.base(hogarId)}/propuestas/${propuesta}/descartar/`,
      null,
    );
  }

  fijar(hogarId: number, { tipo, titulo, fuente, argumentos }: GraficoDelChat) {
    return this.http.post<unknown>(`${this.base(hogarId)}/graficos-fijados/`, {
      tipo,
      titulo,
      fuente,
      argumentos,
    });
  }

  /**
   * La respuesta, en streaming (Server-Sent Events). Con HttpClient y no con EventSource (solo hace GET y no deja
   * poner la cabecera Authorization) ni con fetch a pelo (se saltaría los interceptores: el token, el refresh tras un
   * 401, los errores). Con `reportProgress` y `responseType: 'text'`, cada evento de progreso trae el texto recibido
   * hasta ahora (`partialText`): se leen los eventos nuevos. Cancelar la suscripción aborta la petición: el backend
   * lo nota y deja de pagar al modelo.
   */
  preguntar(
    hogarId: number,
    conversacion: number,
    { texto, archivo }: Pregunta,
  ): Observable<EventoChat> {
    let cuerpo: FormData | { texto: string } = { texto };
    if (archivo) {
      cuerpo = new FormData();
      cuerpo.append('texto', texto);
      cuerpo.append('archivo', archivo);
    }
    const lector = new LectorSSE();
    return this.http
      .post(`${this.base(hogarId)}/conversaciones/${conversacion}/preguntar/`, cuerpo, {
        observe: 'events',
        reportProgress: true,
        responseType: 'text',
      })
      .pipe(
        mergeMap((ev) => {
          if (ev.type === HttpEventType.DownloadProgress) return lector.leer(ev.partialText ?? '');
          if (ev.type === HttpEventType.Response) return lector.leer(ev.body ?? '');
          return [];
        }),
      );
  }
}
