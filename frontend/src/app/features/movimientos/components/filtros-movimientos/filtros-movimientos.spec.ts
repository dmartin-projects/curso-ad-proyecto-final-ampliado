import { TestBed } from '@angular/core/testing';

import { ConsultaMovimientos } from '../../interfaces/movimientos.models';
import { FiltrosMovimientos } from './filtros-movimientos';

/** Módulo 108: en el móvil, categoría y fechas van plegadas tras el botón "Filtros". */
describe('FiltrosMovimientos (plegables en el móvil)', () => {
  async function montar(valor: ConsultaMovimientos) {
    const fixture = TestBed.createComponent(FiltrosMovimientos);
    fixture.componentRef.setInput('valor', valor);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const boton = [...el.querySelectorAll('button')].find((b) =>
      b.textContent!.includes('Filtros'),
    )!;
    return { fixture, el, boton };
  }

  it('el botón dice cuántos filtros plegados están puestos', async () => {
    const { boton } = await montar({ categoria: 3, desde: '2026-11-01' });
    expect(boton.textContent!.trim()).toContain('Filtros (2)');
  });

  it('sin filtros plegados, el botón no muestra número', async () => {
    const { boton } = await montar({ tipo: 'gasto', q: 'bar' }); // estos están siempre a la vista
    expect(boton.textContent!.trim()).toMatch(/Filtros$/);
  });

  it('abre y cierra la parte plegada y lo anuncia con aria-expanded', async () => {
    const { fixture, el, boton } = await montar({});
    const extras = el.querySelector('#filtros-extra')!;
    expect(boton.getAttribute('aria-controls')).toBe('filtros-extra');
    expect(boton.getAttribute('aria-expanded')).toBe('false');
    expect(extras.classList).not.toContain('abiertos');

    boton.click();
    await fixture.whenStable();
    expect(boton.getAttribute('aria-expanded')).toBe('true');
    expect(extras.classList).toContain('abiertos');
  });
});
