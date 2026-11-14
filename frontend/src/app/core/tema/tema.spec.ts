import { TestBed } from '@angular/core/testing';

import { Tema } from './tema';

describe('Tema', () => {
  const html = document.documentElement;
  beforeEach(() => {
    localStorage.clear();
    delete html.dataset['tema'];
  });
  afterEach(() => TestBed.resetTestingModule());

  function crear() {
    const tema = TestBed.inject(Tema);
    TestBed.tick(); // ejecuta el effect
    return tema;
  }

  it('es oscuro por defecto y no marca <html>', () => {
    const tema = crear();
    expect(tema.modo()).toBe('oscuro');
    expect(html.dataset['tema']).toBeUndefined();
  });

  it('al elegir claro lo marca en <html> y lo recuerda', () => {
    const tema = crear();
    tema.elegir('claro');
    TestBed.tick();
    expect(html.dataset['tema']).toBe('claro');
    expect(localStorage.getItem('gastos.tema')).toBe('claro');
  });

  it('arranca con lo que había guardado', () => {
    localStorage.setItem('gastos.tema', 'sistema');
    expect(crear().modo()).toBe('sistema');
    expect(html.dataset['tema']).toBe('sistema');
  });

  it('ignora un valor guardado que no conoce', () => {
    localStorage.setItem('gastos.tema', '"><img src=x>');
    expect(crear().modo()).toBe('oscuro');
    expect(html.dataset['tema']).toBeUndefined();
  });
});
