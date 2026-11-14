import { inject, Service, signal } from '@angular/core';
import { filter, lastValueFrom, map, Subscription, timeout } from 'rxjs';

import { ErrorApi } from '../../../core/http/errores';
import { TiempoReal } from '../../../core/tiempo-real/tiempo-real';
import { AvisoDeAnalisis } from '../interfaces/asistente.models';
import { AsistenteApi } from './asistente-api';

/**
 * El análisis del mes (módulo 105): un trabajo de un minuto que hace Celery. El id de la tarea lo genera el
 * navegador, y sus avisos se escuchan ANTES de pedirlo: así no se pierde ninguno, ni siquiera si el worker es más
 * rápido que la respuesta HTTP. Al terminar, el informe es una conversación más (`analizar` devuelve su id).
 *
 * Y un tope: el aviso final puede no llegar nunca (Redis caído, el WebSocket que se reconecta justo entonces, el
 * worker que muere o el time_limit duro, que lo mata sin pasar por el except que avisa). Sin él, el botón se quedaría
 * bloqueado hasta recargar. SIN_AVISOS_MS sin ningún aviso (el time_limit de la tarea, 300 s, y un margen): se da por
 * perdido, y la lista de conversaciones dirá si el informe llegó.
 */
export const SIN_AVISOS_MS = 330_000;
export const SIN_RESULTADO =
  'No ha llegado el resultado del análisis. Si ha terminado, estará en la lista de conversaciones.';

@Service()
export class AnalisisDelMesStore {
  private readonly api = inject(AsistenteApi);
  private readonly tiempoReal = inject(TiempoReal);
  readonly pasos = signal<string[]>([]);
  readonly enCurso = signal(false);
  readonly error = signal('');
  private escucha?: Subscription;
  private tarea?: { hogarId: number; id: string };

  analizar(hogarId: number): Promise<number | null> {
    const tarea = crypto.randomUUID();
    this.tarea = { hogarId, id: tarea };
    this.pasos.set([]);
    this.error.set('');
    this.enCurso.set(true);
    this.escucha?.unsubscribe();
    return new Promise((resolver) => {
      this.escucha = this.tiempoReal
        .eventos('asistente.analisis')
        .pipe(
          map((m) => m.datos as unknown as AvisoDeAnalisis),
          filter((d) => d.tarea === tarea),
          timeout({ each: SIN_AVISOS_MS }), // cada aviso reinicia la cuenta: un análisis largo que avanza, no
        )
        .subscribe({
          next: (d) => {
            if (d.estado === 'en_curso') this.pasos.update((p) => [...p, d.paso]);
            else
              resolver(this.terminar(d.estado === 'fallido' ? d.paso : '', d.conversacion ?? null));
          },
          error: () => resolver(this.terminar(SIN_RESULTADO, null)),
        });
      lastValueFrom(this.api.analizar(hogarId, tarea)).catch((e: unknown) =>
        resolver(
          this.terminar(
            e instanceof ErrorApi ? e.titulo : 'No se ha podido pedir el análisis.',
            null,
          ),
        ),
      );
    });
  }

  /** Ejercicio 1: pide que pare; el aviso "cancelado" llega cuando el worker lo ve. */
  async cancelar() {
    if (!this.tarea || !this.enCurso()) return;
    this.pasos.update((p) => [...p, 'Cancelando']);
    await lastValueFrom(this.api.cancelarAnalisis(this.tarea.hogarId, this.tarea.id));
  }

  private terminar(error: string, conversacion: number | null): number | null {
    this.error.set(error);
    this.enCurso.set(false);
    this.escucha?.unsubscribe();
    return conversacion;
  }
}
