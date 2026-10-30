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

  it('un 👎 se guarda al pulsarlo y el comentario, si se escribe, después', async () => {
    const { fixture, el, boton, cambios } = montar();
    boton('Respuesta con fallos').click();
    fixture.detectChanges();
    expect(cambios).toEqual([{ valor: 'mal', comentario: '' }]); // la señal no espera al comentario
    expect(el.textContent).toContain('no el resto de la conversación');
    await fixture.whenStable(); // ngModel se engancha al campo de forma asíncrona

    const campo = el.querySelector('textarea') as HTMLTextAreaElement;
    campo.value = '  Eran 776,59 €  ';
    campo.dispatchEvent(new Event('input'));
    (el.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    fixture.detectChanges();
    await fixture.whenStable();
    expect(cambios.at(-1)).toEqual({ valor: 'mal', comentario: 'Eran 776,59 €' });
    expect(el.querySelector('form')).toBeNull();
  });

  it('«Ahora no» cierra el comentario sin mandar nada más', () => {
    const { fixture, el, boton, cambios } = montar();
    boton('Respuesta con fallos').click();
    fixture.detectChanges();
    (
      [...el.querySelectorAll('button')].find((b) =>
        b.textContent?.includes('Ahora no'),
      ) as HTMLButtonElement
    ).click();
    fixture.detectChanges();
    expect([cambios.length, el.querySelector('form')]).toEqual([1, null]);
  });
});
