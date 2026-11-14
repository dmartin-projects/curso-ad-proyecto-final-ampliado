import { TestBed } from '@angular/core/testing';

import { BarraPresupuesto } from './barra-presupuesto';

describe('BarraPresupuesto', () => {
  async function montar(entradas: Record<string, unknown>) {
    const fixture = TestBed.createComponent(BarraPresupuesto);
    for (const [k, v] of Object.entries({
      etiqueta: 'Gastado de Súper',
      estado: 'bien',
      ...entradas,
    })) {
      fixture.componentRef.setInput(k, v);
    }
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  it('es un meter accesible con el importe en palabras', async () => {
    const el = await montar({ gastado: 226.1, importe: 400 });
    const meter = el.querySelector('[role="meter"]')!;
    expect(meter.getAttribute('aria-label')).toBe('Gastado de Súper');
    expect(meter.getAttribute('aria-valuenow')).toBe('226.1');
    expect(meter.getAttribute('aria-valuetext')).toMatch(/226[.,]10 de .*400[.,]00/);
  });

  it('no se sale de la barra aunque te pases', async () => {
    const el = await montar({ gastado: 500, importe: 400, estado: 'pasado' });
    expect((el.querySelector('.relleno') as HTMLElement).style.width).toBe('100%');
  });

  it('la raya de hoy solo aparece si se le pasa dónde cae', async () => {
    expect((await montar({ gastado: 1, importe: 2 })).querySelector('.hoy')).toBeNull();
    const el = await montar({ gastado: 1, importe: 2, hoy: 50 });
    expect((el.querySelector('.hoy') as HTMLElement).style.left).toBe('50%');
  });
});
