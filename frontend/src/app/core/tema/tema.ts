import { DOCUMENT } from '@angular/common';
import { effect, inject, Injectable, signal } from '@angular/core';

export type ModoTema = 'oscuro' | 'claro' | 'sistema';

const CLAVE = 'gastos.tema';
const MODOS: readonly ModoTema[] = ['oscuro', 'claro', 'sistema'];

/**
 * Módulo 108: oscuro por defecto, claro o "como el sistema" si la persona lo elige.
 *
 * Solo pone data-tema en <html>; los colores salen de light-dark() en styles.scss. La elección se
 * guarda en localStorage, que es una comodidad de este navegador (no un dato de la cuenta): si el
 * almacenamiento no está disponible (modo privado, bloqueado), se usa el oscuro y no falla nada.
 */
@Injectable({ providedIn: 'root' })
export class Tema {
  private readonly html = inject(DOCUMENT).documentElement;
  readonly modo = signal<ModoTema>(leer());

  constructor() {
    effect(() => {
      const modo = this.modo();
      if (modo === 'oscuro') delete this.html.dataset['tema'];
      else this.html.dataset['tema'] = modo;
      try {
        localStorage.setItem(CLAVE, modo);
      } catch {
        // sin almacenamiento: el tema dura lo que la pestaña
      }
    });
  }

  elegir(modo: ModoTema) {
    this.modo.set(modo);
  }
}

function leer(): ModoTema {
  try {
    const guardado = localStorage.getItem(CLAVE);
    // nunca confiar en lo guardado: solo uno de los tres valores conocidos llega al DOM
    return MODOS.find((m) => m === guardado) ?? 'oscuro';
  } catch {
    return 'oscuro';
  }
}
