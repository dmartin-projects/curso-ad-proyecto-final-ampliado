import { TestBed } from '@angular/core/testing';

import { proveedoresDeTest } from '../../../../testing/proveedores';
import { CambioDeValoracion, ValorDeValoracion } from '../../interfaces/asistente.models';
import { ValoracionDeRespuesta } from './valoracion';

describe('ValoracionDeRespuesta (módulo 103)', () => {
  function montar(valor: ValorDeValoracion | null = null) {
    TestBed.configureTestingModule({ providers: proveedoresDeTest() });
    const fixture = TestBed.createComponent(ValoracionDeRespuesta);
    fixture.componentRef.setInput('valor', valor);
    const cambios: CambioDeValoracion[] = [];
    fixture.componentInstance.cambiar.subscribe((c) => cambios.push(c));
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    const boton = (nombre: string) =>
      el.querySelector(`button[aria-label="${nombre}"]`) as HTMLButtonElement;
    return { fixture, el, cambios, boton };
  }

  it('el marcado se anuncia (aria-pressed) y pulsarlo otra vez lo quita', () => {
    const { boton, cambios } = montar('bien');
    expect(boton('Respuesta útil').getAttribute('aria-pressed')).toBe('true');
    expect(boton('Respuesta con fallos').getAttribute('aria-pressed')).toBe('false');
    boton('Respuesta útil').click();
    expect(cambios).toEqual([{ valor: null, comentario: '' }]);
  });

  it('un 👎 no se guarda al pulsarlo: primero el aviso, y se guarda al enviar (con o sin comentario)', async () => {
    const { fixture, el, boton, cambios } = montar();
    boton('Respuesta con fallos').click();
    fixture.detectChanges();
    expect(cambios).toEqual([]); // aún no está en la cola de revisión
    expect(el.textContent).toContain('Al enviarlo, alguien del equipo podrá leer');
    expect(boton('Respuesta con fallos').getAttribute('aria-pressed')).toBe('true');
    await fixture.whenStable(); // ngModel se engancha al campo de forma asíncrona

    const campo = el.querySelector('textarea') as HTMLTextAreaElement;
    campo.value = '  Eran 776,59 €  ';
    campo.dispatchEvent(new Event('input'));
    (el.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    fixture.detectChanges();
    await fixture.whenStable();
    expect(cambios).toEqual([{ valor: 'mal', comentario: 'Eran 776,59 €' }]);
    expect(el.querySelector('form')).toBeNull();
  });

  it('enviar sin comentario también guarda el 👎', () => {
    const { fixture, el, boton, cambios } = montar();
    boton('Respuesta con fallos').click();
    fixture.detectChanges();
    (el.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    expect(cambios).toEqual([{ valor: 'mal', comentario: '' }]);
  });

  it('«Cancelar» cierra el formulario sin guardar nada', () => {
    const { fixture, el, boton, cambios } = montar();
    boton('Respuesta con fallos').click();
    fixture.detectChanges();
    (
      [...el.querySelectorAll('button')].find((b) =>
        b.textContent?.includes('Cancelar'),
      ) as HTMLButtonElement
    ).click();
    fixture.detectChanges();
    expect([cambios.length, el.querySelector('form')]).toEqual([0, null]);
    expect(boton('Respuesta con fallos').getAttribute('aria-pressed')).toBe('false');
  });
});
